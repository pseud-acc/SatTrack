// SatTrack: Who it's for (/for) and What satellites do (D-144). The pages are plain HTML and read without this file. It adds:
// - the ⓘ bubbles: a source that is a plain line without a script opens from its button instead;
// - on the journalists' guide, one question at a time, and the buttons that copy a sentence with its source.
(function () {
  "use strict";
  var $$ = function (s, e) { return Array.prototype.slice.call((e || document).querySelectorAll(s)); };

  // ---- sources behind an ⓘ: a press keeps it open, a mouse opens it, Escape or a press elsewhere closes it -------------
  function ready() {   // called again when a page swaps its words (static/viewer/satellite_uses.js)
    $$(".gd-info[hidden]").forEach(function (b) { b.hidden = false; var p = pop(b); p.hidden = true; p.classList.add("is-pop"); });
  }
  function pop(b) { return document.getElementById(b.getAttribute("aria-controls")); }
  function set(b, on, kept) {
    var p = pop(b);
    if (!p) return;
    p.hidden = !on; b.setAttribute("aria-expanded", String(on));
    if (on && kept) b.setAttribute("data-kept", ""); if (!on) b.removeAttribute("data-kept");
    if (!on) return;
    p.style.left = "0px";   // under its button, inside the window
    var r = p.getBoundingClientRect(), room = document.documentElement.clientWidth - 8;
    p.style.left = Math.max(8 - r.left, Math.min(0, room - r.right)) + "px";
  }
  function shut(except) { $$(".gd-info[aria-expanded=true]").forEach(function (b) { if (b !== except) set(b, false); }); }
  document.addEventListener("click", function (e) {
    var b = e.target.closest(".gd-info");
    if (!b && e.target.closest(".gd-pop")) return;
    shut(b);
    if (b) set(b, !b.hasAttribute("data-kept"), true);
  });
  document.addEventListener("mouseover", function (e) {
    if (!window.matchMedia("(hover: hover) and (pointer: fine)").matches) return;
    var box = e.target.closest(".gd-ib"), b = box && box.querySelector(".gd-info");
    $$(".gd-info[aria-expanded=true]:not([data-kept])").forEach(function (o) { if (o !== b) set(o, false); });
    if (b && b === e.target.closest(".gd-info") && b.getAttribute("aria-expanded") !== "true") set(b, true);
  });
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape") $$(".gd-info[aria-expanded=true]").forEach(function (b) { set(b, false); b.focus(); });
  });
  window.sattrackGuides = { ready: ready };
  ready();

  // ---- the journalists' questions -------------------------------------------------------------------------------------
  var ask = document.querySelector(".gd-ask");
  if (!ask) return;
  var links = $$("[data-quote]", ask);
  function show(key) {
    links.forEach(function (a) {
      var on = a.getAttribute("data-quote") === key;
      a.classList.toggle("is-on", on);
      if (on) a.setAttribute("aria-current", "true"); else a.removeAttribute("aria-current");
      document.getElementById("quote-" + a.getAttribute("data-quote")).hidden = !on;
    });
    $$(".gd-done", ask).forEach(function (p) { p.textContent = ""; });
  }
  function fromAddress() {
    var key = location.hash.replace("#quote-", "");
    show(links.some(function (a) { return a.getAttribute("data-quote") === key; }) ? key : links[0].getAttribute("data-quote"));
  }
  ask.classList.add("is-picker");
  links.forEach(function (a) {
    a.addEventListener("click", function (e) {
      if (e.ctrlKey || e.metaKey || e.shiftKey) return;
      e.preventDefault();
      history.replaceState(null, "", a.getAttribute("href"));   // the address names the question, so it can be shared
      show(a.getAttribute("data-quote"));
    });
  });
  window.addEventListener("hashchange", fromAddress);
  fromAddress();

  $$("button[data-copy]", ask).forEach(function (b) {
    b.hidden = false;
    b.addEventListener("click", function () {
      var quote = b.closest(".gd-quote"), done = quote.querySelector(".gd-done");
      var copied = navigator.clipboard && window.isSecureContext ? navigator.clipboard.writeText(b.getAttribute("data-copy")) : Promise.reject();
      copied.then(function () { done.textContent = "Copied, with its source."; }, function () {   // no clipboard here: pick the words out to copy by hand
        var r = document.createRange();
        r.setStart(quote.querySelector(".gd-says"), 0); r.setEndAfter(quote.querySelector(".gd-cite"));
        getSelection().removeAllRanges(); getSelection().addRange(r);
        done.textContent = "Selected. Copy it with Ctrl+C, or your phone’s Copy.";
      });
    });
  });
})();

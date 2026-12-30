/* Google Analytics, only for visitors who allow it (D-139). Runs on every page, before and after a choice.

   - No choice yet: a strip under the menu asks. Nothing is asked of Google, and nothing on the page waits for an answer.
   - "Allow": the choice is kept on this device and Google's tag is added once the page is idle.
   - "No thanks", or changing to it on /privacy: the choice is kept, the tag is told to stop and its cookies go.
   - A browser that sends Global Privacy Control has already said no: it isn't asked, and nothing loads.
   The buttons on /privacy ([data-analytics]) use the same code; <html data-analytics> says which state the page shows.
   Google gets each page's address without what follows ? or #: a shared Passes link can hold a place. */
(function () {
  "use strict";
  var KEY = "sattrack-analytics", ID = "G-LF4EP2J2F8", HOST = "https://www.googletagmanager.com/gtag/js?id=";
  var root = document.documentElement, loaded = false, bar = null, now = "";

  function kept() { try { return localStorage.getItem(KEY); } catch (e) { return null; } }
  function keep(v) { try { localStorage.setItem(KEY, v); } catch (e) { /* storage is off: the choice lasts for this page */ } }
  function clean() { return location.origin + location.pathname; }
  function gtag() { window.dataLayer.push(arguments); }

  function clearCookies() {
    var host = location.hostname, site = host.split(".").slice(-2).join(".");
    document.cookie.split(";").forEach(function (c) {
      var name = c.split("=")[0].trim();
      if (!/^_ga(_[A-Za-z0-9]+)?$/.test(name)) return;
      ["", "; domain=" + host, "; domain=." + site].forEach(function (d) { document.cookie = name + "=; path=/; max-age=0" + d; });
    });
  }
  function followAddress() {   // before Google's own listener, so each page view it adds carries the clean address
    ["pushState", "replaceState"].forEach(function (k) {
      var was = history[k];
      history[k] = function () { var r = was.apply(this, arguments); gtag("set", { page_location: clean() }); return r; };
    });
    window.addEventListener("popstate", function () { gtag("set", { page_location: clean() }); });
  }
  function load() {
    window["ga-disable-" + ID] = false;
    if (loaded) return;
    loaded = true;
    window.dataLayer = window.dataLayer || [];
    followAddress();
    gtag("js", new Date());
    gtag("set", { page_location: clean() });
    gtag("config", ID, { page_location: clean(), page_referrer: document.referrer.split(/[?#]/)[0], allow_google_signals: false, allow_ad_personalization_signals: false });
    function add() {
      if (now !== "yes" || !/(^|\.)sattrackapp\.com$/.test(location.hostname)) return;   // previews and tests never reach the real figures
      var tag = document.createElement("script");
      tag.async = true; tag.src = HOST + ID;
      document.head.appendChild(tag);
    }
    function idle() { (window.requestIdleCallback || function (f) { return setTimeout(f, 1); })(add, { timeout: 2000 }); }
    if (document.readyState === "complete") idle(); else window.addEventListener("load", idle);
  }
  function apply(state) {
    now = state;
    root.setAttribute("data-analytics", state);
    if (state === "yes") load();
    else { window["ga-disable-" + ID] = true; clearCookies(); }
    if (bar && state !== "ask") { bar.remove(); bar = null; root.removeAttribute("data-ask"); }
  }
  function ask() {
    bar = document.createElement("section");
    bar.className = "st-ask"; bar.id = "analytics-ask"; bar.setAttribute("aria-label", "Google Analytics");
    bar.innerHTML = '<p>Can we use Google Analytics to see how SatTrack is used? It sets cookies. <a href="/privacy">Privacy</a></p>'
      + '<div><button type="button" class="st-btn" data-analytics-set="no">No thanks</button>'
      + '<button type="button" class="st-btn" data-analytics-set="yes">Allow</button></div>';
    document.body.appendChild(bar);
    root.setAttribute("data-ask", "");
    var fit = function () { root.style.setProperty("--st-ask-h", (bar ? bar.offsetHeight : 0) + "px"); };
    fit();
    if (window.ResizeObserver) new ResizeObserver(fit).observe(bar);   // also when /privacy hides it
  }

  document.addEventListener("click", function (e) {
    var b = e.target.closest && e.target.closest("[data-analytics-set]");
    if (!b) return;
    keep(b.getAttribute("data-analytics-set")); apply(b.getAttribute("data-analytics-set"));
  });
  window.addEventListener("storage", function (e) { if (e.key === KEY && (e.newValue === "yes" || e.newValue === "no")) apply(e.newValue); });

  var choice = kept();
  if (choice !== "yes" && choice !== "no") choice = navigator.globalPrivacyControl ? "no" : "ask";
  apply(choice);
  if (choice === "ask") { if (document.body) ask(); else document.addEventListener("DOMContentLoaded", ask); }
})();

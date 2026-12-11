/* PREVIEW ONLY (look refresh, 11 Dec 2026): the colour theme and font switcher. Does nothing unless the page has the
   Preview control, which app/layouts/layout_navbar.py renders only when SATTRACK_DESIGN_PREVIEW=1.
   Also day/night shading and the star field on the tracker's globe (?daynight=on|off, ?sky=on|off; both on).
   The choice comes from the address (?theme=ink|slate|navy, ?font=source|inter|plex), else from this browser's
   store, else the defaults (ink, source). ?preview=off hides the control (for measurements and screenshots).
   Themes are token sets in assets/03_tokens_preview.css, picked by <html data-theme>. The globe reads its colours
   when it starts, so a theme change reloads the page. Inter and IBM Plex Sans load from Google Fonts here only. */
(function () {
  "use strict";
  var THEMES = ["ink", "slate", "navy"], FONTS = ["source", "inter", "plex"];
  var GOOGLE = {
    inter: "https://fonts.googleapis.com/css2?family=Inter:wght@400;600&display=swap",
    plex: "https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;600&display=swap"
  };
  var root = document.documentElement, applied = false;

  function stored(key) { try { return localStorage.getItem("sattrack-preview-" + key); } catch (e) { return null; } }
  function store(key, value) { try { localStorage.setItem("sattrack-preview-" + key, value); } catch (e) { /* not kept */ } }
  function loadFont(font) {
    if (!GOOGLE[font] || document.getElementById("st-preview-font-" + font)) return;
    var link = document.createElement("link");
    link.rel = "stylesheet"; link.id = "st-preview-font-" + font; link.href = GOOGLE[font];
    document.head.appendChild(link);
  }
  function apply() {
    var query = new URLSearchParams(location.search);
    var theme = query.get("theme"), font = query.get("font");
    if (THEMES.indexOf(theme) < 0) theme = stored("theme");
    if (FONTS.indexOf(font) < 0) font = stored("font");
    if (THEMES.indexOf(theme) < 0) theme = "ink";
    if (FONTS.indexOf(font) < 0) font = "source";
    store("theme", theme); store("font", font);
    if (theme === "ink") root.removeAttribute("data-theme"); else root.setAttribute("data-theme", theme);
    if (font === "source") root.removeAttribute("data-font"); else { root.setAttribute("data-font", font); loadFont(font); }
    // Day/night shading and the star field on the tracker's globe: on unless switched off
    var look = {};
    ["daynight", "sky"].forEach(function (key) {
      var v = query.get(key);
      if (v !== "on" && v !== "off") v = stored(key);
      if (v !== "on" && v !== "off") v = "on";
      store(key, v);
      look[key] = v;
      if (v === "off") root.setAttribute("data-" + key, "off"); else root.removeAttribute("data-" + key);
    });
    if (window.sattrackViewer && window.sattrackViewer.setLook) {
      window.sattrackViewer.setLook({ daynight: look.daynight === "on", sky: look.sky === "on" });
    }
    return { theme: theme, font: font, daynight: look.daynight, sky: look.sky, hide: query.get("preview") === "off" };
  }

  function start(control) {
    var now = apply();
    applied = true;
    control.hidden = now.hide;
    control.querySelectorAll("select[data-preview]").forEach(function (select) {
      var key = select.getAttribute("data-preview");
      select.value = now[key];
      select.addEventListener("change", function () {
        store(key, select.value);
        var url = new URL(location.href);
        url.searchParams.delete(key);        // the address no longer overrides the choice
        history.replaceState(null, "", url.toString());
        if (key === "theme") location.reload(); else apply();
      });
    });
  }

  // Dash draws the top bar after this file runs: wait for the control, and do nothing at all if it never comes
  var tries = 0;
  (function wait() {
    var control = document.getElementById("st-preview");
    if (control) { if (!applied) start(control); return; }
    if (++tries < 100) setTimeout(wait, 50);
  })();
})();

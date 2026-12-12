/* PREVIEW ONLY (look refresh, 11 Dec 2026): the colour theme and font switcher. Does nothing unless the page has the
   Preview control, which app/layouts/layout_navbar.py renders only when SATTRACK_DESIGN_PREVIEW=1.
   Also day/night shading and the sky on the tracker's globe: ?daynight=on|off,
   ?sky=off|drawn|tycho|nasa-stars|nasa-calm|nasa-full (and -2k versions of the last two), ?moon=off|label|big2|big, ?rim=on|off.
   Round 4: ?lights=on|off (city lights on the night side, NASA Black Marble; off by default).
   The top menu trial (12 Dec): ?menu=now|fleets|tools, on <html data-menu> (see app/layouts/layout_navbar.py).
   The choice comes from the address (?theme=ink|slate|navy, ?font=source|inter|plex), else from this browser's
   store, else the defaults (ink, source). ?preview=off hides the control (for measurements and screenshots).
   Themes are token sets in assets/03_tokens_preview.css, picked by <html data-theme>. The globe reads its colours
   when it starts, so a theme change reloads the page. Inter and IBM Plex Sans load from Google Fonts here only. */
(function () {
  "use strict";
  var THEMES = ["ink", "slate", "navy"], FONTS = ["source", "inter", "plex"];
  var SKIES = ["off", "drawn", "tycho", "nasa-stars", "nasa-calm", "nasa-full", "nasa-calm-2k", "nasa-full-2k", "nasa-crisp-2k", "nasa-crisp-2k-grain", "nasa-crisp-2k-r4"];
  var GOOGLE = {
    inter: "https://fonts.googleapis.com/css2?family=Inter:wght@400;600&display=swap",
    plex: "https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;600&display=swap"
  };
  var MENUS = ["tools", "fleets", "now"];   // (12 Dec) the top menu trial: ?menu=now|fleets|tools, default tools
  // owner, 12 Dec; the others default to their first value. Round 6 (owner on round 5's soft rim: "Yes - looks
  // good"): the rim is on unless switched off (?rim=off)
  var DEFAULTS = { sky: "nasa-crisp-2k", moon: "big", rim: "on" };
  var root = document.documentElement, applied = false;

  function stored(key) { try { return localStorage.getItem("sattrack-preview-" + key); } catch (e) { return null; } }
  function store(key, value) { try { localStorage.setItem("sattrack-preview-" + key, value); } catch (e) { /* not kept */ } }
  function loadFont(font) {
    if (!GOOGLE[font] || document.getElementById("st-preview-font-" + font)) return;
    var link = document.createElement("link");
    link.rel = "stylesheet"; link.id = "st-preview-font-" + font; link.href = GOOGLE[font];
    document.head.appendChild(link);
  }
  // The owner's new defaults (12 Dec) replace a sky and Moon choice kept from before them, once
  if (stored("defaults") !== "3") {   // "3": the menu's default became tools
    try { ["sky", "moon", "menu"].forEach(function (k) { localStorage.removeItem("sattrack-preview-" + k); }); } catch (e) { /* none kept */ }
    store("defaults", "3");
  }
  // Round 6: the rim's new default replaces an "off" kept from before it, once
  if (stored("defaults-r6") !== "1") {
    try { localStorage.removeItem("sattrack-preview-rim"); } catch (e) { /* none kept */ }
    store("defaults-r6", "1");
  }
  // The menu is set at once, before the top bar is drawn, so the entries never jump
  (function () {
    var menu = new URLSearchParams(location.search).get("menu");
    if (MENUS.indexOf(menu) < 0) menu = stored("menu");
    root.setAttribute("data-menu", MENUS.indexOf(menu) < 0 ? MENUS[0] : menu);
  })();
  // The Fleets menu: opening one purpose closes the others, so the menu stays short on a phone
  document.addEventListener("toggle", function (event) {
    var group = event.target;
    if (!group.classList || !group.classList.contains("st-fleet-group") || !group.open) return;
    group.parentNode.querySelectorAll(".st-fleet-group[open]").forEach(function (other) { if (other !== group) other.open = false; });
  }, true);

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
    // (12 Dec) the sky is a choice of pictures; the Moon and the rim of air are extras, off unless switched on
    var CHOICES = { daynight: ["on", "off"], sky: SKIES, moon: ["off", "label", "big2", "big"], rim: ["off", "on"],
                    inactive: ["blue", "grey"], menu: MENUS,   // (12 Dec) the colour of inactive objects' dots: a trial
                    lights: ["off", "on"] };   // (round 4) city lights on the night side: a trial, off unless switched on
    Object.keys(CHOICES).forEach(function (key) {
      var allowed = CHOICES[key], v = query.get(key);
      if (allowed.indexOf(v) < 0) v = stored(key);
      if (allowed.indexOf(v) < 0) v = DEFAULTS[key] || allowed[0];
      store(key, v);
      look[key] = v;
      root.setAttribute("data-" + key, v);
    });
    if (window.sattrackViewer && window.sattrackViewer.setLook) {
      window.sattrackViewer.setLook({ daynight: look.daynight === "on", sky: look.sky, moon: look.moon, rim: look.rim === "on",
                                    lights: look.lights === "on" });
    }
    return { theme: theme, font: font, daynight: look.daynight, sky: look.sky, moon: look.moon, rim: look.rim, inactive: look.inactive, menu: look.menu, lights: look.lights,
             hide: query.get("preview") === "off" };
  }

  function start(control) {
    var now = apply();
    applied = true;
    control.hidden = now.hide;
    // City lights show on the night side only: with day and night off the switch is not offered, and says why
    function lightsNeedNight() {
      var lights = document.getElementById("st-preview-lights"), night = document.getElementById("st-preview-daynight");
      if (!lights || !night) return;
      lights.disabled = night.value === "off";
      lights.title = lights.disabled ? "Turn day and night on to see the city lights" : "";
    }
    control.querySelectorAll("select[data-preview]").forEach(function (select) {
      var key = select.getAttribute("data-preview");
      select.value = now[key];
      select.addEventListener("change", function () {
        store(key, select.value);
        var url = new URL(location.href);
        url.searchParams.delete(key);        // the address no longer overrides the choice
        history.replaceState(null, "", url.toString());
        if (key === "theme" || key === "inactive") location.reload(); else apply();
        lightsNeedNight();
      });
    });
    lightsNeedNight();
  }

  // Dash draws the top bar after this file runs: wait for the control, and do nothing at all if it never comes
  var tries = 0;
  (function wait() {
    var control = document.getElementById("st-preview");
    if (control) { if (!applied) start(control); return; }
    if (++tries < 100) setTimeout(wait, 50);
  })();
})();

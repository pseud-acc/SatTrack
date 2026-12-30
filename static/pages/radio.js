// SatTrack: the Radio satellites page, /radio (D-128; app/core/radio.py). The list of amateur satellites is plain HTML
// from the server and each row is a link, so the page reads and works without this file. It adds, in the browser:
// - the visitor's place (the one Passes remembers, else a guess from the device's time zone). It is used only here:
//   it is in no request and no address (D-081);
// - each satellite's next pass, and the frequency to tune to through it (Doppler);
// - two separate choices, each with one meaning: which satellites (Amateur, or All signals) and when (any time, or above
//   me now). The columns, the filters and the panel are the same in all four (owner, 27 Dec 2026).
// Positions: SGP4 through satellite.js and static/passes/passes_core.js, the code Passes uses.
(function () {
  "use strict";
  var root = document.getElementById("page-radio");
  if (!root) return;
  var cfg = JSON.parse(root.getAttribute("data-config") || "{}");
  var C = 299792.458, MIN_ANGLE = 10, HOUR = 3600000, STORE = "sattrack.passes.v1", FEW = 8, MORE = 50;
  var KIND = { voice: "Voice", linear: "Linear", pic: "Pictures", data: "Data", beacon: "Beacon" };
  var LONG = { voice: "Voice repeater (FM)", linear: "Linear transponder (SSB, Morse)", pic: "Pictures (SSTV)", data: "Data relay (digipeater)", beacon: "Beacon or telemetry" };
  var BANDS = [["", "Any frequency", 0, 1e12], ["v", "144 to 146 MHz", 144e6, 146e6], ["u", "430 to 440 MHz", 430e6, 440e6], ["w", "137 to 138 MHz", 137e6, 138e6], ["s", "Above 1 GHz", 1e9, 1e12]];
  var core = null, eng = null, lib = null, sats = null, byId = {}, recs = {}, obs = null, run = 0;
  var S = window.sattrackRadio = { all: false, now: false, kind: "", band: "", limit: FEW, listed: [], openMore: false, place: null, guess: false, sel: null, next: {}, over: {}, setting: false, ready: false, error: null };
  var $ = function (id) { return document.getElementById(id); };
  var wide = function () { return window.matchMedia("(min-width: 1000px)").matches; };

  // ---- small builders: every text from the data goes in as text, never as markup ------------------------------------
  function h(tag, attrs) {
    var el = document.createElement(tag), kids = Array.prototype.slice.call(arguments, 2);
    Object.keys(attrs || {}).forEach(function (k) {
      if (attrs[k] === null || attrs[k] === undefined || attrs[k] === false) return;
      if (k.slice(0, 2) === "on") el.addEventListener(k.slice(2), attrs[k]); else el.setAttribute(k, attrs[k] === true ? "" : attrs[k]);
    });
    kids.reduce(function (a, k) { return a.concat(k); }, []).forEach(function (k) {
      if (k !== null && k !== undefined && k !== false) el.appendChild(typeof k === "object" ? k : document.createTextNode(String(k)));
    });
    return el;
  }
  function svg(tag, attrs, text) {
    var el = document.createElementNS("http://www.w3.org/2000/svg", tag);
    Object.keys(attrs).forEach(function (k) { el.setAttribute(k, attrs[k]); });
    if (text !== undefined) el.textContent = text;
    return el;
  }
  var pad = function (v) { return String(v).padStart(2, "0"); };
  var hm = function (ms) { var d = new Date(ms); return pad(d.getHours()) + ":" + pad(d.getMinutes()); };
  var mhz = function (hz) { return (hz / 1e6).toFixed(3); };
  var band = function (a, b) { return a === null ? null : mhz(a) + (b && b !== a ? " to " + mhz(b) : ""); };
  var mid = function (a, b) { return b ? (a + b) / 2 : a; };
  var DAY = function (ms) { return new Date(ms).toLocaleDateString("en-GB", { weekday: "short" }); };
  var MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" ");
  var day = function (iso) { return Number(iso.slice(8, 10)) + " " + MONTHS[Number(iso.slice(5, 7)) - 1] + " " + iso.slice(0, 4); };
  var today = function (ms) { return new Date(ms).toDateString() === new Date().toDateString(); };
  var when = function (ms) { return (today(ms) ? "" : DAY(ms) + " ") + hm(ms); };

  // ---- orbits and Doppler ----------------------------------------------------------------------------------------------
  function rec(s) {
    if (!(s.id in recs)) {
      var o = s.o, r = null;
      try {
        r = lib.json2satrec({ OBJECT_NAME: s.n, OBJECT_ID: "", NORAD_CAT_ID: s.id, EPOCH: o[0], MEAN_MOTION: o[1], ECCENTRICITY: o[2],
          INCLINATION: o[3], RA_OF_ASC_NODE: o[4], ARG_OF_PERICENTER: o[5], MEAN_ANOMALY: o[6], EPHEMERIS_TYPE: 0, CLASSIFICATION_TYPE: "U",
          ELEMENT_SET_NO: 999, REV_AT_EPOCH: 0, BSTAR: o[7], MEAN_MOTION_DOT: o[8], MEAN_MOTION_DDOT: o[9] });
        if (!r || r.error) r = null;
      } catch (e) { r = null; }
      recs[s.id] = r;
    }
    return recs[s.id];
  }
  // How fast the satellite is moving away, km/s (negative: coming closer), from its distance half a second either side
  function away(r, ms) {
    var a = eng.look(r, obs, ms - 500), b = eng.look(r, obs, ms + 500);
    return a && b ? b.range - a.range : null;
  }
  var sent = function (g) { return mid(g.d, g.D) * (1 + (g.x || 0) / 1e9); };   // what it really sends: SatNOGS's measured drift
  var hear = function (g, v) { return sent(g) * (1 - v / C); };                  // tune the receiver here
  var send = function (g, v) { return mid(g.u, g.U) * (1 + v / C); };            // and transmit here, to arrive on frequency

  // The next pass above 10 degrees within a day: {rise, set, peak}, {always: true}, or null
  function nextPass(s, now) {
    var r = rec(s);
    if (!r) return null;
    var facts = core.orbitFactsOf(s.o[1], s.o[2], s.o[3]);
    if (!facts || !core.canRise(facts, S.place.lat, MIN_ANGLE)) return null;
    // Already up: look through the whole day in one go, so a pass of many hours (a very high orbit) is this pass, not the next
    var up = eng.angle(r, obs, now) > MIN_ANGLE, spans = up ? [[0, 24]] : [[0, 4], [4, 12], [12, 24]];
    for (var i = 0; i < spans.length; i++) {
      var out = eng.findPasses(r, obs, now + spans[i][0] * HOUR, now + spans[i][1] * HOUR, MIN_ANGLE, s.p);
      if (out.always) { if (up || (i === 0 && (s.p || 0) > 1200)) return { always: true }; continue; }
      if (out.passes.length) {
        var p = out.passes[0], t = p.rise.t;
        while (up && t > now - 24 * HOUR && eng.angle(r, obs, t - 60000) > MIN_ANGLE) t -= 60000;   // its real start
        if (t < p.rise.t) { var l = eng.look(r, obs, t); p.rise = Object.assign({}, p.rise, { t: t, az: l ? l.az : p.rise.az }); }
        return p;
      }
    }
    return null;
  }

  // ---- the place ---------------------------------------------------------------------------------------------------------
  function readPlace() {
    try {
      var doc = JSON.parse(window.localStorage.getItem(STORE) || "null");
      var c = doc && doc.v === 1 && doc.place && core.cleanPlace(doc.place.lat, doc.place.lon);
      if (c) return { lat: c.lat, lon: c.lon, name: typeof doc.place.name === "string" ? doc.place.name.slice(0, 80) : null };
    } catch (e) { /* no storage: guess */ }
    return null;
  }
  function keepPlace(p, remember) {
    try {
      if (!remember) return;
      var doc = JSON.parse(window.localStorage.getItem(STORE) || "null");
      var recent = doc && Array.isArray(doc.recent) ? doc.recent : [];
      recent = [p].concat(recent.filter(function (r) { return r && (r.lat !== p.lat || r.lon !== p.lon); })).slice(0, 5);
      window.localStorage.setItem(STORE, JSON.stringify({ v: 1, place: p, recent: recent }));
    } catch (e) { /* storage is off: the place lasts for this visit */ }
  }
  var getJson = function (url) { return fetch(url, { credentials: "same-origin" }).then(function (r) { if (!r.ok) throw new Error(String(r.status)); return r.json(); }); };
  function guessPlace() {
    if (!cfg.zones) return Promise.resolve(null);
    return getJson(cfg.zones).then(function (doc) {
      var zone = Intl.DateTimeFormat().resolvedOptions().timeZone;
      var hit = (doc.records || []).find(function (r) { return r.zone === zone; });
      return hit ? { lat: hit.latitude, lon: hit.longitude, name: hit.place } : null;
    }).catch(function () { return null; });
  }
  var placeName = function () { return S.place ? S.place.name || core.formatPlace(S.place.lat, S.place.lon) : ""; };
  function usePlace(p, guess) {
    var c = core.cleanPlace(p.lat, p.lon);
    if (!c) return;
    S.place = { lat: c.lat, lon: c.lon, name: p.name || null }; S.guess = !!guess; S.setting = false; S.next = {};
    obs = eng.observer(c.lat, c.lon);
    if (!guess && window.sattrackDidOnce) window.sattrackDidOnce("radio_passes_found");   // a place they chose, never which
    drawPlace(); compute();
  }
  function drawPlace() {
    var el = $("rd-place");
    el.replaceChildren(h("span", null, S.place ? [S.guess ? "Near " : "For ", h("b", null, placeName().replace(/^near /, "")), S.guess ? h("span", { class: "rd-guess" }, " (from your time zone)") : ""] : "Passes need a place"),
      h("button", { type: "button", id: "rd-change", "aria-expanded": String(S.setting), "aria-controls": "rd-setplace", onclick: function () { S.setting = !S.setting; drawPlace(); if (S.setting) $("rd-town").focus(); } }, S.place ? "Change" : "Set your place"));
    var box = $("rd-setplace");
    box.hidden = !S.setting;
    if (!S.setting) return;
    var note = h("p", { class: "rd-mu", role: "status", id: "rd-placenote" }, "Your place stays in this browser. It is never sent to SatTrack.");
    var town = h("input", { type: "text", id: "rd-town", autocomplete: "off", placeholder: "Nearest town or city", "aria-label": "Nearest town or city" });
    var hits = h("div", { class: "rd-hits", id: "rd-hits" }), keep = h("input", { type: "checkbox", id: "rd-keep" });
    keep.checked = !!readPlace();
    var choose = function (p) { keepPlace(p, keep.checked); usePlace(p, false); $("rd-change").focus(); };
    var places = null;
    town.addEventListener("input", function () {
      var q = town.value.trim().toLowerCase();
      if (!cfg.places || q.length < 2) { hits.replaceChildren(); return; }
      places = places || getJson(cfg.places).then(function (d) { return d.records || []; }).catch(function () { places = null; return []; });
      places.then(function (list) {
        if (town.value.trim().toLowerCase() !== q) return;
        var found = list.filter(function (p) { return p.name.toLowerCase().indexOf(q) === 0; }).sort(function (a, b) { return (b.population || 0) - (a.population || 0); }).slice(0, 6);
        hits.replaceChildren.apply(hits, found.length ? found.map(function (p) {
          return h("button", { type: "button", onclick: function () { choose({ lat: core.round2(p.latitude), lon: core.round2(p.longitude), name: p.name }); } }, p.name, h("span", { class: "rd-mu" }, " " + (p.country || "")));
        }) : [h("p", { class: "rd-mu" }, "No town by that name. Try a larger one nearby.")]);
      });
    });
    var here = window.isSecureContext && navigator.geolocation ? h("button", { type: "button", class: "st-btn", id: "rd-here", onclick: function () {
      note.textContent = "Asking your browser for your location…";
      navigator.geolocation.getCurrentPosition(function (pos) { var c = core.cleanPlace(pos.coords.latitude, pos.coords.longitude); if (c) choose({ lat: c.lat, lon: c.lon, name: "your location" }); },
        function () { note.textContent = "Your browser didn't share a location. Type a town instead."; }, { maximumAge: 600000, timeout: 20000 });
    } }, "Use my location") : null;
    box.replaceChildren(h("div", { class: "rd-placerow" }, town, here), hits, h("label", { class: "rd-keep" }, keep, " Remember on this device"), note);
  }

  // ---- working out the passes: the rows on screen first, a few at a time so the page stays quick ------------------------
  function compute() {
    if (!S.place || !sats) return;
    if (S.now) sky(Date.now());
    draw();
    passes();
  }
  // Next passes for the rows on screen, a few at a time so the page stays quick; the open satellite first
  function passes() {
    var mine = ++run, now = Date.now(), queue = S.listed.slice();
    if (!S.place) return;
    S.done = false;
    if (S.sel) queue.unshift(S.sel);
    (function step() {
      if (mine !== run) return;
      var until = Date.now() + 24;
      while (queue.length && Date.now() < until) {
        var id = queue.shift();
        if (!(id in S.next) && byId[id]) { S.next[id] = nextPass(byId[id], now); fillRow(id); if (id === S.sel) drawPanel(); }
      }
      if (queue.length) setTimeout(step, 0); else { S.done = true; }
    })();
  }
  var lasts = function (p) { var m = Math.max(1, Math.round((p.set.t - p.rise.t) / 60000)); return m < 90 ? m + " min" : Math.floor(m / 60) + " h " + (m % 60 ? m % 60 + " min" : ""); };
  function fillRow(id) {
    if (!(id in S.next)) return;
    var cell = document.querySelector('#rd-list .rd-row[data-sat="' + id + '"] [data-next]'), p = S.next[id];
    if (!cell) return;
    var up = p && !p.always && p.rise.t <= Date.now();
    cell.replaceChildren.apply(cell, !p ? [h("span", { class: "rd-mu" }, "None in 24 h")] : p.always ? [h("b", null, "Always up")]
      : [h("b", null, up ? "Up now" : when(p.rise.t)), h("span", { class: "rd-mu" }, up ? "until " + when(p.set.t) : "for " + lasts(p))]);
  }

  // What is above 10 degrees now: {id: its height}
  function sky(now) {
    S.at = now; S.over = {};
    sats.forEach(function (s) { var r = rec(s), l = r && eng.look(r, obs, now); if (l && l.el >= MIN_ANGLE) S.over[s.id] = l.el; });
  }

  // ---- drawing ---------------------------------------------------------------------------------------------------------
  function sigRow(g, v) {
    return h("li", { class: "rd-sig" },
      h("span", { class: "rd-what" }, h("b", null, g.t), h("span", { class: "rd-mu" }, [g.a ? "Amateur" : "Not amateur", g.m, "edited " + day(g.e)].filter(Boolean).join(", ")),
        g.f ? h("span", { class: "rd-warn" }, g.f) : null, g.q ? h("span", { class: "rd-warn" }, "Unconfirmed") : null),
      h("span", { class: "rd-hz" }, h("b", null, band(g.d, g.D)), v === null || v === undefined ? null : h("span", { class: "rd-mu" }, "now " + mhz(hear(g, v)))));
  }
  // Height through the pass, with the time, direction and frequencies at five moments under it
  function passChart(s, g, p) {
    var W = 360, H = 104, r = rec(s), n = 40, pts = [], i;
    for (i = 0; i <= n; i++) { var t = p.rise.t + (p.set.t - p.rise.t) * i / n, l = eng.look(r, obs, t); pts.push([t, l ? l.el : 0, l ? l.az : 0]); }
    var X = function (k) { return 36 + (W - 72) * k / n; }, Y = function (e) { return H - 6 - (H - 34) * e / 90; };
    var el = svg("svg", { viewBox: "0 0 " + W + " " + H, role: "img", "aria-label": "Height above the horizon through the pass, up to " + Math.round(p.peak.el) + " degrees" });
    el.appendChild(svg("line", { x1: 0, x2: W, y1: H - 6, y2: H - 6, class: "rd-axis" }));
    el.appendChild(svg("polyline", { points: pts.map(function (q, k) { return X(k).toFixed(1) + "," + Y(q[1]).toFixed(1); }).join(" "), class: "rd-path" }));
    var top = pts.reduce(function (b, q, k) { return q[1] > pts[b][1] ? k : b; }, 0), five = [0, 10, 20, 30, 40];
    five.forEach(function (k) { el.appendChild(svg("circle", { cx: X(k), cy: Y(pts[k][1]), r: 3.5, class: "rd-dot" })); });
    el.appendChild(svg("text", { x: X(top), y: Y(pts[top][1]) - 10, "text-anchor": "middle" }, "highest, " + Math.round(p.peak.el) + "° up"));
    var gap = Math.floor(Math.max(0, Y(pts[top][1]) - 28));   // no empty sky above a low pass
    el.setAttribute("viewBox", "0 " + gap + " " + W + " " + (H - gap));
    var line = function (label, f, strong) {
      return h("tr", null, h("th", { scope: "row" }, label), five.map(function (k) { return h("td", null, strong ? h("b", null, f(k)) : f(k)); }));
    };
    var v = five.reduce(function (o, k) { o[k] = away(r, pts[k][0]) || 0; return o; }, {});
    return [el, h("table", { class: "rd-tune" }, h("tbody", null,
      line("Time", function (k) { return hm(pts[k][0]); }, true), line("Look", function (k) { return core.dir16(pts[k][2]); }),
      line("Listen", function (k) { return mhz(hear(g, v[k])); }), g.a && g.u !== null ? line("Send", function (k) { return mhz(send(g, v[k])); }) : null)),
      h("p", { class: "rd-mu rd-small" }, "MHz, allowing for the satellite's motion (Doppler)" + (g.k === "linear" ? ", at the middle of the band." : ".")
        + (g.x ? " Its frequency has drifted from the published one, which is allowed for too." : ""))];
  }
  // A satellite that never sets has no pass to draw: where it sits in the sky instead, by compass direction and height, with
  // the path it follows over a day if it moves enough to matter
  function spotChart(s, l) {
    var W = 360, H = 124, base = H - 26, r = rec(s), now = Date.now(), mid = Math.round(l.az / 45) * 45, pts = [], i;
    var off = function (az) { return ((az - mid + 540) % 360) - 180; };
    for (i = 0; i <= 96; i++) { var q = eng.look(r, obs, now + i * HOUR / 4); if (q) pts.push([off(q.az), q.el]); }
    var far = pts.reduce(function (m, q) { return Math.max(m, Math.abs(q[0])); }, 0), half = far <= 85 ? 90 : 180;
    var moves = pts.reduce(function (m, q) { return Math.max(m, Math.abs(q[1] - l.el), Math.abs(q[0] - off(l.az)) * Math.cos(l.el * Math.PI / 180)); }, 0);
    var still = moves <= 2, drawn = moves > 8;   // a smaller path would be hidden behind the dot
    var X = function (d) { return W / 2 + (W / 2 - 24) * d / half; }, Y = function (e) { return base - (base - 28) * Math.max(0, e) / 90; };
    var el = svg("svg", { viewBox: "0 0 " + W + " " + H, role: "img", "aria-label": "Where it is in the sky: " + core.dir16(l.az) + ", " + Math.round(l.el) + " degrees above the horizon" });
    el.appendChild(svg("line", { x1: 0, x2: W, y1: base, y2: base, class: "rd-axis" }));
    for (i = -half; i <= half; i += half / 2) el.appendChild(svg("text", { x: X(i), y: H - 6, "text-anchor": "middle", class: "rd-dir" }, core.dir16((mid + i + 360) % 360)));
    if (drawn) {
      var run = [], flush = function () { if (run.length > 1) el.appendChild(svg("polyline", { points: run.join(" "), class: "rd-path" })); run = []; };
      pts.forEach(function (q, k) { if (k && Math.abs(q[0] - pts[k - 1][0]) > half) flush(); run.push(X(q[0]).toFixed(1) + "," + Y(q[1]).toFixed(1)); });
      flush();
    }
    var x = X(off(l.az)), y = Y(l.el);
    el.appendChild(svg("line", { x1: x, x2: x, y1: base, y2: y, class: "rd-drop" }));
    el.appendChild(svg("circle", { cx: x, cy: y, r: 5, class: "rd-dot" }));
    el.appendChild(svg("text", { x: x, y: y - 11, "text-anchor": "middle" }, (drawn ? "now, " : "") + Math.round(l.el) + "° up"));
    var top = Math.floor(Math.max(0, pts.reduce(function (m, q) { return Math.min(m, Y(q[1])); }, y) - 28));   // no empty sky above it
    el.setAttribute("viewBox", "0 " + top + " " + W + " " + (H - top));
    return [el, h("p", { class: "rd-mu rd-small" }, still ? "It stays at this spot day and night, so a fixed dish can point at it."
      : drawn ? "The line is its path over the next 24 hours." : "It wanders up to " + Math.ceil(moves) + "° from this spot over the next 24 hours.")];
  }
  var kindWords = function (g) { return g.a ? LONG[g.k] : g.t + (g.m && g.t.indexOf(g.m) < 0 ? " (" + g.m + ")" : ""); };
  function reminder(s, g, p) {
    var esc = function (t) { return String(t).replace(/\\/g, "\\\\").replace(/;/g, "\\;").replace(/,/g, "\\,").replace(/\n/g, "\\n"); };
    var fold = function (l) { var out = "", bytes = 0, enc = new TextEncoder(); Array.from(l).forEach(function (ch) { var b = enc.encode(ch).length; if (bytes + b > 74) { out += "\r\n "; bytes = 1; } out += ch; bytes += b; }); return out; };
    var r = rec(s), link = "https://www.sattrackapp.com/satellite/" + s.id + "#sat-sec-radio";
    var at = [["Start", p.rise.t], ["Highest", p.peak.t], ["End", p.set.t]].map(function (m) {
      var v = away(r, m[1]) || 0, l = eng.look(r, obs, m[1]);
      return m[0] + " " + hm(m[1]) + ", look " + core.dir16(l ? l.az : 0) + ": listen " + mhz(hear(g, v)) + (g.a && g.u !== null ? ", send " + mhz(send(g, v)) : "") + " MHz";
    });
    var text = kindWords(g) + (g.c ? ", access tone " + g.c + " Hz" : "") + ". Highest " + Math.round(p.peak.el) + " degrees.\n" + at.join("\n")
      + "\nTimes can shift by a few minutes as the orbit changes: " + link + "\nFrequencies: SatNOGS DB, CC BY-SA 4.0. " + core.SOURCE_LINE;
    return ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//SatTrack//Radio//EN", "CALSCALE:GREGORIAN", "METHOD:PUBLISH", "BEGIN:VEVENT",
      "UID:sattrack-radio-" + s.id + "-" + core.utcStamp(p.rise.t) + "@sattrackapp.com", "DTSTAMP:" + core.utcStamp(Date.now()),
      "DTSTART:" + core.utcStamp(p.rise.t), "DTEND:" + core.utcStamp(Math.max(p.set.t, p.rise.t + 60000)), "SUMMARY:" + esc(s.n + " on " + mhz(sent(g)) + " MHz"),
      "DESCRIPTION:" + esc(text), "URL:" + link, "BEGIN:VALARM", "ACTION:DISPLAY", "DESCRIPTION:" + esc(s.n + " passes over in 10 minutes"), "TRIGGER:-PT10M",
      "END:VALARM", "END:VEVENT", "END:VCALENDAR"].map(fold).join("\r\n") + "\r\n";
  }
  S.reminder = reminder;
  function download(name, text) {
    var url = URL.createObjectURL(new Blob([text], { type: "text/calendar" })), a = h("a", { href: url, download: name });
    document.body.appendChild(a); a.click(); a.remove(); setTimeout(function () { URL.revokeObjectURL(url); }, 10000);
  }
  var links = function (s, extra) {
    return h("div", { class: "rd-acts" }, extra, S.next[s.id] && S.next[s.id].always ? null : h("a", { class: "st-btn", href: "/passes?sat=" + s.id + "&show=all" }, "All passes"),
      h("a", { class: "st-btn", href: "/sat_visualisation#v=1&sat=" + s.id }, "Show on globe"));
  };
  // Which signals the choices and filters allow; a satellite's own order puts its amateur signals first
  function allowed() {
    var b = BANDS.find(function (x) { return x[0] === S.band; });
    return function (g) { return (S.all || g.a) && (!S.kind || (S.kind === "two" ? g.a && g.u !== null : g.k === S.kind)) && g.d >= b[2] && g.d < b[3]; };
  }
  // "Low Earth orbit. Circles the Earth every 1 h 35 min.": why a pass is short, long, or never ends
  function orbitLine(s) {
    if (!s.b) return null;
    var m = Math.round(s.p || 0), time = m < 90 ? m + " min" : Math.floor(m / 60) + " h" + (m % 60 ? " " + m % 60 + " min" : "");
    return h("p", { class: "rd-orbit" }, h("b", null, s.b), h("span", { class: "rd-mu" }, /^Geostat/.test(s.b) ? ". Circles once a day, in step with the Earth's turning." : /^Geosyn/.test(s.b) ? ". Circles about once a day." : m ? ". Circles the Earth every " + time + "." : "."));
  }
  function panel(s) {
    var g = s.s.find(allowed()) || s.s[0], p = S.next[s.id], heard = s.h, now = Date.now();
    var l = S.place && p && (p.always || p.rise.t <= now) ? eng.look(rec(s), obs, now) : null, v = l ? away(rec(s), now) : null;
    var rest = s.s.filter(function (x) { return x !== g; }), out = [h("h2", null, s.n, s.c ? h("span", { class: "rd-mu" }, " " + s.c) : null), orbitLine(s),
      h("dl", { class: "rd-main2" }, h("div", null, h("dt", null, "Listen, MHz"), h("dd", null, band(g.d, g.D))), g.a ? h("div", null, h("dt", null, "Transmit, MHz"), h("dd", null, band(g.u, g.U) || "Receive only")) : null),
      h("p", { class: "rd-mu" }, kindWords(g) + (g.a && g.c ? ", access tone " + g.c + " Hz" : "") + (g.i ? ", inverting: tune up to transmit lower" : "") + ". Last edited " + day(g.e) + "."),
      g.a ? null : h("p", { class: "rd-warn" }, "Not an amateur channel. It may be silent, and listening may be restricted where you live."),
      g.f ? h("p", { class: "rd-warn" }, g.f) : null,
      heard ? h("p", null, "Reports in the last 30 days: ", h("b", null, heard[1].toLocaleString("en-GB") + " heard"), (heard[2] ? ", " + heard[2].toLocaleString("en-GB") + " telemetry only" : "") + ", " + heard[3].toLocaleString("en-GB") + " not heard") : null];
    var remind = null, live = l ? h("p", null, "Look ", h("b", null, core.dir16(l.az) + ", " + Math.round(l.el) + "° up"), ". Tune to ", h("b", null, mhz(hear(g, v)) + " MHz"), " now.") : null;
    if (S.place && p && !p.always) {
      out.push(h("div", { class: "rd-pass" }, h("h3", null, l ? "Up now, until " + when(p.set.t) : "Next pass: " + when(p.rise.t) + " to " + hm(p.set.t)), live,
        h("p", { class: "rd-mu" }, lasts(p) + ", " + core.dir16(p.rise.az) + " to " + core.dir16(p.set.az)), passChart(s, g, p)));
      if (p.rise.t > now) remind = h("button", { type: "button", class: "st-btn st-btn-primary", id: "rd-remind", onclick: function () { download("sattrack-" + s.id + "-radio.ics", reminder(s, g, p)); } }, "Remind me");
    } else if (S.place && s.id in S.next) {
      out.push(h("div", { class: "rd-pass" }, p ? [h("h3", null, "Always above your horizon"), live].concat(l ? spotChart(s, l) : []) : h("p", null, "It doesn't rise above 10° here in the next 24 hours.")));
    }
    out.push(links(s, remind));
    if (rest.length) {
      var more = h("details", { class: "rd-more" }, h("summary", null, "Its " + (rest.length === 1 ? "other signal" : rest.length + " other signals")), h("ul", { class: "rd-sigs" }, rest.map(function (x) { return sigRow(x, v); })));
      more.open = S.openMore; more.addEventListener("toggle", function () { S.openMore = more.open; });
      out.push(more);
    }
    out.push(h("p", null, h("a", { href: "/satellite/" + s.id + "#sat-sec-radio" }, "See its page")));
    return out;
  }
  function drawPanel() {
    var side = $("rd-side"), kids = S.sel && byId[S.sel] ? panel(byId[S.sel]) : null, anchor = S.sel ? document.querySelector('#rd-list .rd-row[data-sat="' + S.sel + '"]') : null;
    side.hidden = !kids || !anchor;
    if (side.hidden) return;
    side.replaceChildren.apply(side, kids.filter(Boolean));
    if (wide()) { var cols = document.querySelector(".rd-cols"); if (side.parentNode !== cols) cols.appendChild(side); }
    else if (anchor.nextSibling !== side) anchor.after(side);   // a phone: under the row it belongs to
  }
  function mark() {
    document.querySelectorAll(".rd-row").forEach(function (r) { if (Number(r.getAttribute("data-sat")) === S.sel) r.setAttribute("aria-current", "true"); else r.removeAttribute("aria-current"); });
  }
  function select(id) { S.sel = id; S.openMore = false; mark(); drawPanel(); }

  // ---- finding one satellite: by the start of any word of its names, spaces and hyphens ignored ("so50", "zarya"), or by
  // catalogue number; anywhere in the names only when nothing starts that way
  var plain = function (t) { return String(t || "").toLowerCase().replace(/[^a-z0-9]/g, ""); };
  function find(text) {
    var q = plain(text);
    S.query = text.trim(); S.hits = null;
    if (!q) return;
    var starts = function (name) { var t = String(name || "").toLowerCase(), at = /[a-z0-9]+/g, m; while ((m = at.exec(t))) if (plain(t.slice(m.index)).indexOf(q) === 0) return true; return false; };
    var hits = sats.filter(function (s) { return starts(s.n) || starts(s.c) || String(s.id).indexOf(q) === 0; });
    if (!hits.length) hits = sats.filter(function (s) { return plain(s.n).indexOf(q) >= 0 || plain(s.c).indexOf(q) >= 0; });
    S.hits = {}; hits.forEach(function (s) { S.hits[s.id] = s; });
  }
  // Matches the choices leave out (not amateur, below the horizon, filtered) still lead to their own page
  function drawFound(shown) {
    var box = $("rd-found");
    box.hidden = !S.hits;
    if (!S.hits) return;
    var here = {}; shown.forEach(function (s) { here[s.id] = 1; });
    var all = Object.keys(S.hits), rest = all.filter(function (id) { return !here[id]; }).map(function (id) { return S.hits[id]; });
    if (!all.length) { box.replaceChildren(h("p", null, "No satellite with a recorded signal matches \u201c" + S.query + "\u201d. Try part of its name or its catalogue number.")); return; }
    if (!rest.length) { box.replaceChildren(); return; }
    box.replaceChildren(h("h2", { class: "rd-gh" }, rest.length + (rest.length === 1 ? " match" : " matches") + " outside your filters"),
      h("div", null, rest.slice(0, 12).map(function (s) {
        var why = !S.all && !s.s.some(function (g) { return g.a; }) ? "No amateur signal" : S.now && !(s.id in S.over) ? "Not above you now" : "Another kind of signal or frequency";
        return h("a", { class: "rd-row rd-hit", href: "/satellite/" + s.id + "#sat-sec-radio" }, h("span", { class: "rd-c1" }, h("b", null, s.n), h("span", { class: "rd-mu" }, why)),
          h("span", { class: "rd-c4 rd-mu" }, s.s.length + (s.s.length === 1 ? " signal" : " signals")));
      })), rest.length > 12 ? h("p", { class: "rd-mu" }, "Type more of the name to narrow these " + rest.length + ".") : "");
  }

  function heardWords(s) {
    if (!s.h || !s.h[0]) return "";
    var iso = s.h[0], ago = Math.round((Date.parse(new Date().toISOString().slice(0, 10)) - Date.parse(iso.slice(0, 10))) / 86400000);
    return (ago <= 0 ? "Today" : ago === 1 ? "Yesterday" : day(iso).slice(0, -5)) + ", " + iso.slice(11, 16);
  }
  function rowOf(s, ok) {
    var g = s.s.find(ok);
    return h("a", { class: "rd-row", href: "/satellite/" + s.id + "#sat-sec-radio", "data-sat": s.id },
      h("span", { class: "rd-c1" }, h("b", null, s.n), h("span", { class: "rd-mu" }, (g.a ? KIND[g.k] : "Not amateur") + (s.c ? ", " + s.c : ""))),
      h("span", { class: "rd-c2" }, band(g.d, g.D)), h("span", { class: "rd-c3" }, heardWords(s) || h("span", { class: "rd-mu" }, "No reports")), h("span", { class: "rd-c4", "data-next": "" }));
  }
  // One list for every choice: the most recently heard first, then the rest (amateur first; highest first when it is "now")
  function draw() {
    var ok = allowed(), needPlace = S.now && !S.place, twoDays = Date.now() - 48 * HOUR, side = $("rd-side"), list = $("rd-list");
    [["amateur", !S.all], ["all", S.all]].forEach(function (b) { $("rd-" + b[0]).setAttribute("aria-pressed", String(b[1])); $("rd-" + b[0]).classList.toggle("x-on", b[1]); });
    $("rd-now").checked = S.now;
    document.querySelector("[data-next-head]").hidden = !S.place;
    var shown = needPlace ? [] : sats.filter(function (s) { return (!S.now || s.id in S.over) && (!S.hits || s.id in S.hits) && s.s.some(ok); });
    var t = function (s) { return s.h && s.h[0] ? Date.parse(s.h[0] + (/Z|[+-]\d\d:/.test(s.h[0].slice(10)) ? "" : "Z")) : 0; }, am = function (s) { return s.s.some(function (g) { return g.a; }) ? 0 : 1; };
    var groups = [["recent", "heard in the last 2 days", shown.filter(function (s) { return t(s) >= twoDays; })], ["month", "heard in the last 30 days", shown.filter(function (s) { return t(s) && t(s) < twoDays; })],
      ["rest", "with no reports in the last 30 days", shown.filter(function (s) { return !t(s); })]];
    $("rd-count").replaceChildren.apply($("rd-count"), needPlace ? ["Set your place to see what is above you now."] : [h("b", null, shown.length.toLocaleString("en-GB") + (shown.length === 1 ? " satellite" : " satellites")),
      (S.now ? " above you at " + hm(S.at) : "") + (S.all ? " with a recorded signal" : " with an amateur signal") + (S.hits ? ", matching \u201c" + S.query + "\u201d" : "") + "."]);
    document.querySelector(".rd-cols").appendChild(side);   // out of the list while it is redrawn
    list.querySelectorAll(".rd-group").forEach(function (x) { x.remove(); });
    S.listed = [];
    groups.forEach(function (x) {
      if (!x[2].length) return;
      x[2].sort(x[0] === "rest" ? function (a, b) { return am(a) - am(b) || (S.now ? S.over[b.id] - S.over[a.id] : a.n.localeCompare(b.n)); } : function (a, b) { return t(b) - t(a); });
      var part = x[0] === "rest" ? x[2].slice(0, S.limit) : x[2], left = x[2].length - part.length;
      part.forEach(function (s) { S.listed.push(s.id); });
      list.appendChild(h("section", { class: "rd-group", "data-group": x[0] }, h("h2", { class: "rd-gh" }, h("span", { "data-count": "" }, x[2].length.toLocaleString("en-GB")), " " + x[1]),
        part.map(function (s) { return rowOf(s, ok); }), left ? h("button", { type: "button", class: "st-btn rd-morebtn", onclick: function () { S.limit += MORE; draw(); passes(); } }, "Show " + Math.min(MORE, left) + " more") : null));
    });
    list.querySelector(".rd-head").hidden = !shown.length;
    // Passes for several satellites at once: the first ones listed, as many as a Passes link holds
    var ids = S.listed.slice(0, 20), plan = $("rd-allpasses");
    plan.hidden = !ids.length; plan.href = "/passes?sat=" + ids.join(",") + "&show=all";
    plan.textContent = ids.length < shown.length ? "See the first " + ids.length + " satellites' passes" : "See all their passes";
    if (S.listed.indexOf(S.sel) < 0) S.sel = wide() && S.listed.length ? S.listed[0] : null;
    S.listed.forEach(fillRow);
    mark(); drawFound(shown); drawPanel();
  }
  function change() {
    S.limit = FEW;
    if (S.now && S.place) sky(Date.now());
    draw(); passes();
  }
  function choose(all, now) {
    S.all = all; S.now = now;
    var tag = [S.all ? "all" : "", S.now ? "now" : ""].filter(Boolean).join("-");
    try { window.history.replaceState(null, "", window.location.pathname + (tag ? "#" + tag : "")); } catch (e) { /* the address stays */ }
    change();
  }

  // ---- start -------------------------------------------------------------------------------------------------------------
  root.addEventListener("click", function (e) {
    var b = e.target.closest("button[data-choose]"), r = e.target.closest(".rd-row");
    if (b) { choose(b.getAttribute("data-choose") === "all", S.now); return; }
    if (!r || r.classList.contains("rd-hit") || !S.ready || e.metaKey || e.ctrlKey || e.shiftKey || e.button) return;   // a new tab still opens its page
    e.preventDefault();
    var id = Number(r.getAttribute("data-sat"));
    select(!wide() && S.sel === id ? null : id);
  });
  $("rd-find").addEventListener("input", function () { find(this.value); change(); });
  $("rd-band").addEventListener("change", function () { S.band = this.value; change(); });
  $("rd-kind").addEventListener("change", function () { S.kind = this.value; change(); });
  $("rd-now").addEventListener("change", function () { choose(S.all, this.checked); });
  if (!cfg.signals) return;   // no vendor files: the list stays a list of links
  Promise.all([import(cfg.core), import(cfg.satellite + "dist/io.js"), import(cfg.satellite + "dist/propagation.js"), import(cfg.satellite + "dist/transforms.js"),
    import(cfg.satellite + "dist/sun.js"), import(cfg.satellite + "dist/shadow.js"), getJson(cfg.signals)]).then(function (m) {
    core = m[0]; lib = { json2satrec: m[1].json2satrec };
    eng = core.engine({ sgp4: m[2].sgp4, gstime: m[3].gstime || m[2].gstime, eciToEcf: m[3].eciToEcf, geodeticToEcf: m[3].geodeticToEcf, sunPos: m[4].sunPos, shadowFraction: m[5].shadowFraction });
    sats = m[6].satellites; sats.forEach(function (s) { byId[s.id] = s; });
    $("rd-bar").hidden = false; $("rd-tools").hidden = false; S.ready = true;
    BANDS.forEach(function (b) { $("rd-band").appendChild(h("option", { value: b[0] }, b[1])); });
    var tag = window.location.hash.slice(1).split("-");
    S.all = tag[0] === "all"; S.now = tag[tag.length - 1] === "now";
    draw();
    var saved = readPlace();
    return saved ? usePlace(saved, false) : guessPlace().then(function (p) { if (p) usePlace(p, true); else drawPlace(); });
  }).then(function () {
    window.matchMedia("(min-width: 1000px)").addEventListener("change", draw);
    var n = 0;
    setInterval(function () {   // the open satellite's frequency "now" every 5 seconds; what is above every 30; passes that ended, again
      if (document.hidden || !S.place) return;
      n++;
      var p = S.sel && S.next[S.sel], busy = $("rd-list").contains(document.activeElement) || $("rd-side").contains(document.activeElement);
      if (busy) return;
      var ended = n % 6 ? [] : Object.keys(S.next).filter(function (id) { var q = S.next[id]; return q && !q.always && q.set.t < Date.now(); });
      ended.forEach(function (id) { delete S.next[id]; });
      if (ended.length || (S.now && n % 6 === 0)) compute();
      else if (p && (p.always || p.rise.t <= Date.now())) drawPanel();
    }, 5000);
  }).catch(function (e) { S.error = String(e); });
})();

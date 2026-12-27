// SatTrack: the Radio satellites page, /radio (D-128; app/core/radio.py). The list of amateur satellites is plain HTML
// from the server and each row is a link, so the page reads and works without this file. It adds, in the browser:
// - the visitor's place (the one Passes remembers, else a guess from the device's time zone). It is used only here:
//   it is in no request and no address (D-081);
// - each satellite's next pass, and the frequency to tune to through it (Doppler);
// - "All overhead": every satellite with a recorded signal above the horizon now.
// Positions: SGP4 through satellite.js and static/passes/passes_core.js, the code Passes uses.
(function () {
  "use strict";
  var root = document.getElementById("page-radio");
  if (!root) return;
  var cfg = JSON.parse(root.getAttribute("data-config") || "{}");
  var C = 299792.458, MIN_ANGLE = 10, HOUR = 3600000, STORE = "sattrack.passes.v1", SHOW = 40;
  var KIND = { voice: "Voice", linear: "Linear", pic: "Pictures", data: "Data", beacon: "Beacon" };
  var LONG = { voice: "Voice repeater (FM)", linear: "Linear transponder (SSB, Morse)", pic: "Pictures (SSTV)", data: "Data relay (digipeater)", beacon: "Beacon or telemetry" };
  var BANDS = [["", "Any frequency", 0, 1e12], ["v", "144 to 146 MHz", 144e6, 146e6], ["u", "430 to 440 MHz", 430e6, 440e6], ["w", "137 to 138 MHz", 137e6, 138e6], ["s", "Above 1 GHz", 1e9, 1e12]];
  var core = null, eng = null, lib = null, sats = null, byId = {}, recs = {}, obs = null, run = 0;
  var S = window.sattrackRadio = { view: "amateur", kind: "", band: "", place: null, guess: false, sel: null, next: {}, over: [], more: false, setting: false, ready: false, error: null };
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
    var spans = [[0, 4], [4, 12], [12, 24]];
    for (var i = 0; i < spans.length; i++) {
      var out = eng.findPasses(r, obs, now + spans[i][0] * HOUR, now + spans[i][1] * HOUR, MIN_ANGLE, s.p);
      if (out.always) { if (i === 0 && (s.p || 0) > 1200) return { always: true }; continue; }
      if (out.passes.length) return out.passes[0];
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
    drawPlace(); compute();
  }
  function drawPlace() {
    var el = $("rd-place");
    el.replaceChildren(h("span", null, S.place ? [S.guess ? "Near " : "For ", h("b", null, placeName().replace(/^near /, "")), S.guess ? ", guessed from your time zone" : ""] : "Passes need a place"),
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
    var mine = ++run, now = Date.now();
    if (!S.place || !sats) return;
    sky(now);
    draw();
    var queue = Array.prototype.map.call(document.querySelectorAll("#rd-list .rd-row"), function (r) { return Number(r.getAttribute("data-sat")); });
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
  function fillRow(id) {
    var cell = document.querySelector('#rd-list .rd-row[data-sat="' + id + '"] [data-next]'), p = S.next[id];
    if (!cell) return;
    var up = p && !p.always && p.rise.t <= Date.now();
    cell.replaceChildren.apply(cell, !p ? [h("span", { class: "rd-mu" }, "None in 24 h")] : p.always ? [h("b", null, "Always up")]
      : [h("b", null, up ? "Up now" : when(p.rise.t)), h("span", { class: "rd-mu" }, up ? "until " + hm(p.set.t) : "up to " + Math.round(p.peak.el) + "°")]);
  }

  // Everything above 10 degrees now, highest first
  function sky(now) {
    S.at = now;
    S.over = sats.map(function (s) {
      var r = rec(s), l = r && eng.look(r, obs, now);
      return l && l.el >= MIN_ANGLE ? { s: s, el: l.el, az: l.az, range: l.range } : null;
    }).filter(Boolean).sort(function (a, b) { return b.el - a.el; });
    S.over.forEach(function (o) {   // when it drops below, to the half minute, up to 90 minutes ahead
      var r = rec(o.s); o.to = null;
      for (var t = now + 30000; t <= now + 90 * 60000; t += 30000) if (eng.angle(r, obs, t) < MIN_ANGLE) { o.to = t; break; }
    });
  }

  // ---- drawing ---------------------------------------------------------------------------------------------------------
  function sigRow(g, v) {
    return h("li", { class: "rd-sig" },
      h("span", { class: "rd-what" }, h("b", null, g.t), h("span", { class: "rd-mu" }, [g.a ? "Amateur" : null, g.m, "edited " + day(g.e)].filter(Boolean).join(", ")),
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
    el.appendChild(svg("text", { x: X(top), y: Y(pts[top][1]) - 10, "text-anchor": "middle" }, Math.round(p.peak.el) + "°"));
    var line = function (label, f, strong) {
      return h("tr", null, h("th", { scope: "row" }, label), five.map(function (k) { return h("td", null, strong ? h("b", null, f(k)) : f(k)); }));
    };
    var v = five.reduce(function (o, k) { o[k] = away(r, pts[k][0]) || 0; return o; }, {});
    return [el, h("table", { class: "rd-tune" }, h("tbody", null,
      line("Time", function (k) { return hm(pts[k][0]); }, true), line("Look", function (k) { return core.dir16(pts[k][2]); }),
      line("Listen", function (k) { return mhz(hear(g, v[k])); }), g.u !== null ? line("Send", function (k) { return mhz(send(g, v[k])); }) : null)),
      h("p", { class: "rd-mu rd-small" }, "MHz, allowing for the satellite's motion (Doppler)" + (g.k === "linear" ? ", at the middle of the band." : ".")
        + (g.x ? " Its frequency has drifted from the published one, which is allowed for too." : ""))];
  }
  function reminder(s, g, p) {
    var esc = function (t) { return String(t).replace(/\\/g, "\\\\").replace(/;/g, "\\;").replace(/,/g, "\\,").replace(/\n/g, "\\n"); };
    var fold = function (l) { var out = "", bytes = 0, enc = new TextEncoder(); Array.from(l).forEach(function (ch) { var b = enc.encode(ch).length; if (bytes + b > 74) { out += "\r\n "; bytes = 1; } out += ch; bytes += b; }); return out; };
    var r = rec(s), link = "https://www.sattrackapp.com/satellite/" + s.id + "#sat-sec-radio";
    var at = [["Start", p.rise.t], ["Highest", p.peak.t], ["End", p.set.t]].map(function (m) {
      var v = away(r, m[1]) || 0, l = eng.look(r, obs, m[1]);
      return m[0] + " " + hm(m[1]) + ", look " + core.dir16(l ? l.az : 0) + ": listen " + mhz(hear(g, v)) + (g.u !== null ? ", send " + mhz(send(g, v)) : "") + " MHz";
    });
    var text = LONG[g.k] + (g.c ? ", access tone " + g.c + " Hz" : "") + ". Highest " + Math.round(p.peak.el) + " degrees.\n" + at.join("\n")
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
  function amateurPanel(s) {
    var all = s.s.filter(function (g) { return g.a; }), g = (S.kind && all.find(function (x) { return x.k === S.kind; })) || all[0], p = S.next[s.id], heard = s.h;
    var rest = s.s.length - 1, out = [h("h2", null, s.n, s.c ? h("span", { class: "rd-mu" }, " " + s.c) : null),
      h("dl", { class: "rd-main2" }, h("div", null, h("dt", null, "Listen, MHz"), h("dd", null, band(g.d, g.D))), h("div", null, h("dt", null, "Transmit, MHz"), h("dd", null, band(g.u, g.U) || "Receive only"))),
      h("p", { class: "rd-mu" }, LONG[g.k] + (g.c ? ", access tone " + g.c + " Hz" : "") + (g.i ? ", inverting: tune up to transmit lower" : "") + ". Last edited " + day(g.e) + "."),
      g.f ? h("p", { class: "rd-warn" }, g.f) : null,
      heard ? h("p", null, "Reports in the last 30 days: ", h("b", null, heard[1].toLocaleString("en-GB") + " heard"), (heard[2] ? ", " + heard[2].toLocaleString("en-GB") + " telemetry only" : "") + ", " + heard[3].toLocaleString("en-GB") + " not heard") : null];
    var remind = null;
    if (S.place && p && !p.always) {
      out.push(h("div", { class: "rd-pass" }, h("h3", null, p.rise.t <= Date.now() ? "Up now, until " + hm(p.set.t) : "Next pass: " + when(p.rise.t) + " to " + hm(p.set.t)),
        h("p", { class: "rd-mu" }, Math.max(1, Math.round((p.set.t - p.rise.t) / 60000)) + " min, " + core.dir16(p.rise.az) + " to " + core.dir16(p.set.az)), passChart(s, g, p)));
      if (p.rise.t > Date.now()) remind = h("button", { type: "button", class: "st-btn st-btn-primary", id: "rd-remind", onclick: function () { download("sattrack-" + s.id + "-radio.ics", reminder(s, g, p)); } }, "Remind me");
    } else if (S.place && s.id in S.next) {
      var l = p && eng.look(rec(s), obs, Date.now());
      out.push(h("p", { class: "rd-pass" }, p ? "Always above your horizon: look " + core.dir16(l.az) + ", " + Math.round(l.el) + "° up." : "It doesn't rise above 10° here in the next 24 hours."));
    }
    out.push(links(s, remind), h("p", null, h("a", { href: "/satellite/" + s.id + "#sat-sec-radio" }, rest > 0 ? "See " + (rest === 1 ? "its other signal" : "its " + rest + " other signals") : "See its page")));
    return out;
  }
  var inBand = function () { var b = BANDS.find(function (x) { return x[0] === S.band; }); return function (g) { return g.d >= b[2] && g.d < b[3]; }; };
  function overPanel(o) {
    var ok = inBand(), v = away(rec(o.s), Date.now());
    return [h("h2", null, o.s.n, o.s.c ? h("span", { class: "rd-mu" }, " " + o.s.c) : null),
      h("p", null, "Look ", h("b", null, core.dir16(o.az) + ", " + Math.round(o.el) + "° up"), o.to ? ". Sets at " + hm(o.to) + "." : ". Up for more than 90 minutes."),
      h("ul", { class: "rd-sigs" }, o.s.s.filter(ok).sort(function (a, b) { return b.a - a.a || a.d - b.d; }).map(function (g) { return sigRow(g, v); })),
      h("p", { class: "rd-mu rd-small" }, 'MHz. "Now" allows for the satellite\'s motion (Doppler). Signals not marked Amateur may be silent, and listening to them may be restricted where you live.'),
      links(o.s, null)];
  }
  function drawPanel() {
    var side = $("rd-side"), kids = null, anchor = null;
    if (S.sel && S.view === "amateur") { kids = byId[S.sel] ? amateurPanel(byId[S.sel]) : null; anchor = document.querySelector('#rd-list .rd-row[data-sat="' + S.sel + '"]'); }
    else if (S.sel) { var o = S.over.find(function (x) { return x.s.id === S.sel; }); kids = o ? overPanel(o) : null; anchor = document.querySelector('#rd-over .rd-row[data-sat="' + S.sel + '"]'); }
    side.hidden = !kids || !anchor;
    if (side.hidden) return;
    side.replaceChildren.apply(side, kids.filter(Boolean));
    if (wide()) { var cols = document.querySelector(".rd-cols"); if (side.parentNode !== cols) cols.appendChild(side); }
    else if (anchor.nextSibling !== side) anchor.after(side);   // a phone: under the row it belongs to
  }
  function mark() {
    document.querySelectorAll(".rd-row").forEach(function (r) { if (Number(r.getAttribute("data-sat")) === S.sel) r.setAttribute("aria-current", "true"); else r.removeAttribute("aria-current"); });
  }
  function select(id) { S.sel = id; mark(); drawPanel(); }

  function drawList() {
    var total = 0;
    document.querySelectorAll("#rd-list .rd-group").forEach(function (grp) {
      var n = 0;
      grp.querySelectorAll(".rd-row").forEach(function (r) {
        var show = !S.kind || r.getAttribute("data-kinds").split(" ").indexOf(S.kind) >= 0, s = byId[Number(r.getAttribute("data-sat"))];
        var far = grp.getAttribute("data-group") === "rest" && !S.more && n >= 8;   // the long tail opens on request
        if (show) {
          n++;
          var g = s && s.s.find(function (x) { return x.a && (!S.kind || x.k === S.kind); });
          if (g) { r.querySelector(".rd-c2").textContent = band(g.d, g.D); r.querySelector(".rd-c1 .rd-mu").textContent = KIND[g.k] + (s.c ? ", " + s.c : ""); }
        }
        r.hidden = !show || far;
      });
      total += n;
      grp.hidden = !n; grp.querySelector("[data-count]").textContent = n;
      var btn = grp.querySelector(".rd-morebtn");
      if (grp.getAttribute("data-group") === "rest") {
        if (!btn) { btn = h("button", { type: "button", class: "st-btn rd-morebtn", onclick: function () { S.more = !S.more; drawList(); } }); grp.appendChild(btn); }
        btn.hidden = n <= 8; btn.textContent = S.more ? "Show fewer" : "Show all " + n;
      }
    });
    document.querySelectorAll("#rd-kinds button").forEach(function (b) { b.setAttribute("aria-pressed", String(b.getAttribute("data-kind") === S.kind)); });
    // Passes for several satellites at once: the first ones listed, as many as a Passes link holds
    var ids = Array.prototype.map.call(document.querySelectorAll("#rd-list .rd-group:not([hidden]) .rd-row:not([hidden])"), function (r) { return r.getAttribute("data-sat"); }).slice(0, 20);
    var plan = $("rd-allpasses");
    plan.hidden = !ids.length; plan.href = "/passes?sat=" + ids.join(",") + "&show=all";
    plan.textContent = ids.length < total ? "See the first " + ids.length + " satellites' passes" : "See all their passes";
    var cur = document.querySelector('#rd-list .rd-row[data-sat="' + S.sel + '"]');
    if (wide() && (!cur || cur.hidden)) { var first = document.querySelector("#rd-list .rd-row:not([hidden])"); S.sel = first ? Number(first.getAttribute("data-sat")) : null; }
    else if (cur && cur.hidden) S.sel = null;
    mark();
    return total;
  }
  function drawOver() {
    var box = $("rd-over"), ok = inBand();
    if ($("rd-side").parentNode === box || box.contains($("rd-side"))) document.querySelector(".rd-cols").appendChild($("rd-side"));   // keep it out of the redraw
    if (!S.place) { box.replaceChildren(h("p", null, "Set your place to see what is overhead now.")); return; }
    var list = S.over.filter(function (o) { return o.s.s.some(ok); }), am = list.filter(function (o) { return o.s.s.some(function (g) { return g.a && ok(g); }); }).length;
    var shown = S.moreOver ? list : list.slice(0, SHOW);
    if (!shown.some(function (o) { return o.s.id === S.sel; })) S.sel = wide() && shown.length ? shown[0].s.id : null;
    box.replaceChildren(
      h("div", { class: "rd-kinds rd-bands", role: "group", "aria-label": "What your radio covers" }, BANDS.map(function (b) { return h("button", { type: "button", "data-band": b[0], "aria-pressed": String(b[0] === S.band), onclick: function () { S.band = b[0]; drawOver(); drawPanel(); var again = box.querySelector('[data-band="' + b[0] + '"]'); if (again) again.focus(); } }, b[1]); })),
      h("p", { class: "rd-now", id: "rd-now" }, h("b", null, list.length + (list.length === 1 ? " satellite" : " satellites")), " with a recorded signal above you at " + hm(S.at) + (am ? ", " + am + " with an amateur one" : "") + "."),
      h("div", { class: "rd-head", "aria-hidden": "true" }, h("span", null, "Satellite"), h("span", null, "Listen, MHz"), h("span", null, "Look"), h("span", null, "Until")),
      h("div", null, shown.map(function (o) {
        var gs = o.s.s.filter(ok), g = gs[0], a = gs.some(function (x) { return x.a; });
        return h("a", { class: "rd-row", href: "/satellite/" + o.s.id + "#sat-sec-radio", "data-sat": o.s.id },
          h("span", { class: "rd-c1" }, h("b", null, o.s.n), h("span", { class: "rd-mu" }, (a ? "Amateur, " : "") + gs.length + (gs.length === 1 ? " signal" : " signals"))),
          h("span", { class: "rd-c2" }, band(g.d, g.D)), h("span", { class: "rd-c3 rd-plain" }, core.dir16(o.az) + ", " + Math.round(o.el) + "° up"),
          h("span", { class: "rd-c4" }, h("b", null, o.to ? hm(o.to) : "90 min +"), o.to ? h("span", { class: "rd-mu" }, Math.max(1, Math.round((o.to - S.at) / 60000)) + " min left") : null));
      })),
      list.length > shown.length ? h("button", { type: "button", class: "st-btn rd-morebtn", onclick: function () { S.moreOver = true; drawOver(); drawPanel(); } }, "Show all " + list.length) : "");
    mark();
  }
  function draw() {
    var over = S.view === "overhead";
    $("rd-list").hidden = over; $("rd-over").hidden = !over;
    ["amateur", "overhead"].forEach(function (v) { $("rd-" + v).setAttribute("aria-pressed", String(S.view === v)); });
    document.querySelector("[data-next-head]").textContent = S.place ? "Next pass" : "";
    if (over) drawOver(); else drawList();
    drawPanel();
  }
  function setView(v) {
    S.view = v; S.sel = null;
    try { window.history.replaceState(null, "", v === "overhead" ? "#overhead" : window.location.pathname); } catch (e) { /* the address stays */ }
    if (S.place && v === "overhead") sky(Date.now());
    draw();
  }

  // ---- start -------------------------------------------------------------------------------------------------------------
  root.addEventListener("click", function (e) {
    var b = e.target.closest("button[data-kind], button[data-view]"), r = e.target.closest(".rd-row");
    if (b && b.hasAttribute("data-kind")) { S.kind = b.getAttribute("data-kind"); drawList(); drawPanel(); return; }
    if (b) { setView(b.getAttribute("data-view")); return; }
    if (!r || !S.ready || e.metaKey || e.ctrlKey || e.shiftKey || e.button) return;   // a new tab still opens its page
    e.preventDefault();
    var id = Number(r.getAttribute("data-sat"));
    select(!wide() && S.sel === id ? null : id);
  });
  if (!cfg.signals) return;   // no vendor files: the list stays a list of links
  Promise.all([import(cfg.core), import(cfg.satellite + "dist/io.js"), import(cfg.satellite + "dist/propagation.js"), import(cfg.satellite + "dist/transforms.js"),
    import(cfg.satellite + "dist/sun.js"), import(cfg.satellite + "dist/shadow.js"), getJson(cfg.signals)]).then(function (m) {
    core = m[0]; lib = { json2satrec: m[1].json2satrec };
    eng = core.engine({ sgp4: m[2].sgp4, gstime: m[3].gstime || m[2].gstime, eciToEcf: m[3].eciToEcf, geodeticToEcf: m[3].geodeticToEcf, sunPos: m[4].sunPos, shadowFraction: m[5].shadowFraction });
    sats = m[6].satellites; sats.forEach(function (s) { byId[s.id] = s; });
    $("rd-bar").hidden = false; $("rd-kinds").hidden = false; S.ready = true;
    if (window.location.hash === "#overhead") S.view = "overhead";
    draw();
    var saved = readPlace();
    return saved ? usePlace(saved, false) : guessPlace().then(function (p) { if (p) usePlace(p, true); else drawPlace(); });
  }).then(function () {
    window.matchMedia("(min-width: 1000px)").addEventListener("change", draw);
    var n = 0;
    setInterval(function () {   // the frequency "now" every 5 seconds; what is overhead every 30; passes that ended, again
      if (document.hidden || !S.place) return;
      n++;
      if (S.view === "overhead") {
        if (n % 6 === 0 && !$("rd-over").contains(document.activeElement)) { sky(Date.now()); drawOver(); }
        if (!$("rd-side").contains(document.activeElement)) drawPanel();
      } else if (n % 12 === 0) {
        var ended = Object.keys(S.next).filter(function (id) { var p = S.next[id]; return p && !p.always && p.set.t < Date.now(); });
        ended.forEach(function (id) { delete S.next[id]; });
        if (ended.length) compute();
      }
    }, 5000);
  }).catch(function (e) { S.error = String(e); });
})();

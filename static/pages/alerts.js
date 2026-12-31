// SatTrack's Alerts page (D-149; the page is written by app/core/alerts.py). It keeps the ticks, works out the passes of the
// ticked "over you" alerts here in the browser, makes their calendar file, and hands out the address of the ticked news.
//
// The visitor's place is the Passes page's: set with the same screen (static/passes/passes.js choosePlace), kept in this page's
// memory, or in this browser while "Remember on this device" is ticked. It goes to the pass calculator's workers in a message,
// and nowhere else: not in the address, not in a request, not in the calendar file (which names the place, never its
// coordinates). The address of the page holds the ticks only, so a reload keeps them.
(function () {
  "use strict";
  const page = document.getElementById("page-alerts");
  if (!page) return;
  const C = JSON.parse(page.dataset.config), DAYS = 10, RADIO_ANGLE = 30, CHUNK = 48;
  const $ = (id) => document.getElementById(id);
  const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
  const WEEK = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
  const pad = (n) => String(n).padStart(2, "0");
  const S = { ticks: new Set(C.ticks), kind: C.kind, place: savedPlace(), own: null, method: apple() ? "apple" : "google", found: {}, busy: new Set(), error: null, eg: {}, said: "" };
  window.sattrackAlerts = S;   // for the browser tests
  let core = null, main = null, helpers = [], asks = {}, serial = 0, ready = null, fromMs = 0;

  function h(tag, attrs, ...kids) {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v === null || v === undefined || v === false) continue;
      if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
      else if (k === "checked") e.checked = true;
      else e.setAttribute(k, v === true ? "" : v);
    }
    for (const kid of kids.flat(3)) if (kid !== null && kid !== undefined && kid !== false) e.append(kid.nodeType ? kid : document.createTextNode(String(kid)));
    return e;
  }
  const many = (n, word, words) => `${n.toLocaleString("en-GB")} ${n === 1 ? word : words || word + "s"}`;
  const did = (name) => { if (window.sattrackDid) window.sattrackDid(name); };
  function apple() { return /iPhone|iPad|Macintosh/.test(navigator.userAgent); }

  // ---- the ticks --------------------------------------------------------------------------------------------------------
  const ticked = () => C.order.filter((k) => S.ticks.has(k)), over = () => ticked().filter((k) => C.groups[k] === "you"), news = () => ticked().filter((k) => C.groups[k] !== "you");
  const option = (k) => { const s = $(`al-opt-${k}`); return s ? s.value : ""; };
  const optionWords = (k) => { const s = $(`al-opt-${k}`); return s ? s.selectedOptions[0].textContent : ""; };
  const suggested = () => C.suggest[S.kind] || [];

  // A new kind of visitor swaps the suggested ticks; anything ticked by hand stays
  function setKind(kind) {
    const was = new Set(suggested()), hand = [...S.ticks].filter((k) => !was.has(k));
    S.kind = kind;
    S.ticks = new Set([...suggested(), ...hand]);
    const first = suggested(), row = (k) => page.querySelector(`[data-alert="${k}"]`);
    for (const list of page.querySelectorAll("[data-group]")) {
      const mine = C.order.filter((k) => C.groups[k] === list.dataset.group && !first.includes(k));
      list.querySelector("ul").append(...mine.map(row));
      list.hidden = !mine.length;
    }
    $("al-first").querySelector("ul").append(...first.map(row));
    $("al-first").hidden = !first.length;
    if (first.length) $("al-first-h").textContent = `Suggested for ${C.types[kind]}`;
    $("al-rest").textContent = first.length ? "Every other alert" : "Every alert";
    changed();
  }
  function changed() {
    S.said = "";
    const q = new URLSearchParams();
    if (S.kind) q.set("for", S.kind);
    q.set("tick", ticked().filter((k) => k !== "own").join(","));
    for (const k of ticked()) if ($(`al-opt-${k}`)) q.set(k, option(k));
    history.replaceState(history.state, "", `${location.pathname}?${q.toString().replace(/%2C/g, ",")}`);
    work();
    render();
  }

  page.addEventListener("change", (e) => {
    const t = e.target;
    if (t.id === "al-type") setKind(t.value);
    else if (t.dataset.opt) { S.ticks.add(t.dataset.opt); changed(); }   // a choice made is an alert wanted
    else if (t.type === "checkbox" && t.closest("[data-alert]")) {
      const k = t.closest("[data-alert]").dataset.alert;
      if (t.checked) S.ticks.add(k); else S.ticks.delete(k);
      if (k === "own" && t.checked && !S.own) { S.ticks.delete(k); chooseSatellite(true); }   // ticked once a satellite is chosen
      changed();
    } else if (t.name === "al-method") { S.method = t.value; S.said = ""; render(); }
  });
  $("al-jump").addEventListener("click", (e) => {
    e.preventDefault();
    $("al-how").scrollIntoView();
    $("al-how").focus({ preventScroll: true });
  });

  // On a phone or tablet the strip leaves as the panel it leads to comes up to it
  const foot = page.querySelector(".al-foot");
  let watch = null;
  function watchPanel() {
    if (watch) watch.disconnect();
    watch = new IntersectionObserver(([e]) => foot.classList.toggle("is-past", e.isIntersecting || e.boundingClientRect.top < 0),
      { rootMargin: `0px 0px -${Math.max(0, Math.round(innerHeight - foot.getBoundingClientRect().top))}px 0px` });
    watch.observe($("al-how"));
  }

  // ---- a satellite of the visitor's own: the site's browsable list (assets/07_search.js) ---------------------------------------
  function chooseSatellite(open) {
    const row = page.querySelector('[data-alert="own"]'), had = row.querySelector("#al-own-list");
    $("al-own-choose").setAttribute("aria-expanded", String(open));
    if (had) had.remove();
    if (!open) return;
    const list = h("div", { id: "al-own-list" }, h("p", { role: "status" }, "Loading the list…"));
    row.append(list);
    // the list's script looks for its element when the page changes, so the element goes in once the script is there
    const fill = () => list.replaceChildren(h("label", { for: "sat-search-input" }, "Search for a satellite by name or catalogue number"),
      h("div", { id: "sat-search", class: "st-search", "data-src": C.search, "data-pick": "event", "data-open": "1" }));
    if (window.sattrackSearch) fill();
    else document.head.append(h("script", { src: C.find, onload: fill, onerror: () => list.replaceChildren(h("p", { role: "alert" }, "The list couldn’t load. Reload the page to try again.")) }));
  }
  if ($("al-own-choose")) $("al-own-choose").addEventListener("click", (e) => chooseSatellite(e.target.getAttribute("aria-expanded") !== "true"));
  page.addEventListener("sattrack-pick", async (e) => {
    const id = Number(e.detail && e.detail.satcat_id);
    if (!id) return;
    const words = page.querySelector(`#al-own-list [data-id="${id}"] .st-search-name`) || page.querySelector(`#al-own-list [data-id="${id}"]`);
    S.own = { id, name: (words ? words.firstChild.textContent : "").trim() || `Satellite ${id}` };
    chooseSatellite(false);
    $("al-own-choose").textContent = `${S.own.name} (change)`;
    $("al-own-choose").focus();
    S.ticks.add("own");
    changed();
  });

  // ---- the place ---------------------------------------------------------------------------------------------------------------
  function savedPlace() {   // as static/passes/passes.js keeps it
    try {
      const p = (JSON.parse(localStorage.getItem("sattrack.passes.v1") || "null") || {}).place;
      return p && Math.abs(p.lat) <= 90 && Math.abs(p.lon) <= 180 ? { lat: Number(p.lat), lon: Number(p.lon), name: typeof p.name === "string" ? p.name.slice(0, 80) : null } : null;
    } catch (e) { return null; }
  }
  const placeWords = () => (!S.place.name ? "from your place" : S.place.name.startsWith("near ") ? S.place.name : `from ${S.place.name}`);
  let backTo = null;
  async function openPlace(from) {
    if (!document.getElementById("sattrack-passes-css")) document.head.append(h("link", { rel: "stylesheet", id: "sattrack-passes-css", href: C.css }));
    let mod;
    try { mod = await import(C.module); } catch (e) { S.error = "The place screen couldn’t load. Reload the page to try again."; render(); return; }
    backTo = { id: from, y: scrollY };
    $("al-main").hidden = true; $("al-place").hidden = false;
    if (!(history.state && history.state.alertsPlace)) history.pushState({ alertsPlace: true }, "");   // the phone's Back button comes back here
    await mod.choosePlace($("al-place"), C, { back: "alerts", onDone: (place) => {
      if (place && (!S.place || place.lat !== S.place.lat || place.lon !== S.place.lon)) { S.found = {}; S.busy.clear(); S.said = ""; }
      if (place) S.place = place;
      history.back();
    } });
    scrollTo({ top: 0, behavior: "instant" });
    const title = $("p-title"); if (title) title.focus({ preventScroll: true });
  }
  addEventListener("popstate", () => {
    if ($("al-place").hidden) return;
    $("al-place").hidden = true; $("al-place").replaceChildren(); $("al-main").hidden = false;
    changed();
    scrollTo({ top: backTo.y, behavior: "instant" });
    const b = $(backTo.id) || $("al-add") || $("al-how"); if (b) b.focus({ preventScroll: true });
  });

  // ---- the passes, worked out here ------------------------------------------------------------------------------------------------
  const keyOf = (k) => (k === "iss" ? `sat:${C.iss}` : k === "bright" ? "bright" : `sat:${k === "own" ? S.own.id : option(k)}`);
  function start() {   // the first worker holds the orbits; helpers share the long search
    if (ready) return ready;
    ready = (async () => {
      core = await import(C.core);
      main = worker(C.data);
      await main.up;
    })();
    return ready;
  }
  function worker(data) {
    const w = new Worker(C.worker, { type: "module" }), slot = { w };
    slot.up = new Promise((yes, no) => {
      w.onmessage = ({ data: m }) => {
        if (m.type === "ready" || m.type === "helper-ready") yes();
        else if (m.type === "error" && !asks[m.id]) no(new Error("start"));
        else if (asks[m.id]) { const a = asks[m.id]; delete asks[m.id]; if (m.type === "error") a.no(new Error("passes")); else a.yes(m); }
      };
      w.onerror = () => { no(new Error("worker")); for (const a of Object.values(asks)) if (a.w === w) a.no(new Error("worker")); };
    });
    w.postMessage({ type: "init", data, satellite: C.satellite, core: C.core });
    return slot;
  }
  const ask = (slot, msg) => new Promise((yes, no) => { const id = `a${++serial}`; asks[id] = { yes, no, w: slot.w }; slot.w.postMessage({ ...msg, id }); });

  async function brightest(at) {
    const there = { lat: at.lat, lon: at.lon, minAngle: 10 }, toMs = fromMs + DAYS * 86400000;
    const { items } = await ask(main, { type: "select", sel: { which: "best" }, nowMs: fromMs, ...there });
    const queue = [], out = [];
    for (let i = 0; i < items.length; i += CHUNK) queue.push(items.slice(i, i + CHUNK));
    const size = Math.max(0, Math.min(5, (navigator.hardwareConcurrency || 2) - 2));
    while (helpers.length < size) helpers.push(worker(null));
    const total = queue.length;
    let done = 0;
    await Promise.all([main, ...helpers].map(async (slot) => {
      await slot.up;
      while (queue.length && S.place === at) {
        const { passes } = await ask(slot, { type: "scan", items: queue.shift(), fromMs, toMs, visibleOnly: true, best: true, ...there });
        out.push(...passes);
        const line = $("al-working"); if (line) line.value = ++done / total;
      }
    }));
    for (const x of helpers) x.w.terminate();   // the search is long and rare: its helpers don't wait for another
    helpers = [];
    return core.brightestEachNight(core.mergeFlyingTogether(out));
  }
  async function work() {
    if (!S.place || !C.core) return;
    const want = [...new Set(over().map(keyOf))].filter((k) => !S.found[k] && !S.busy.has(k)), at = S.place;
    if (!want.length) return;
    S.error = null;
    if (!Object.keys(S.found).length && !S.busy.size) fromMs = Date.now();
    for (const k of want) S.busy.add(k);
    render();
    try {
      await start();
      for (const k of want) {
        const got = k === "bright" ? await brightest(at)
          : (await ask(main, { type: "passes", satcatId: Number(k.slice(4)), lat: at.lat, lon: at.lon, fromMs, days: DAYS, minAngle: 10 })).passes;
        if (S.place !== at) return;   // the place moved on: these are for the old one
        S.found[k] = got; S.busy.delete(k);
        render();
      }
    } catch (e) {
      if (S.place !== at) return;
      S.busy.clear(); S.error = "The passes couldn’t be worked out. Reload the page to try again.";
      render();
    }
  }
  function listen(id) {
    const [mhz, kind, edited] = C.signals[id] || [];
    return { listen: `${mhz} MHz (${(kind || "").toLowerCase()})`, credit: `Frequency: SatNOGS DB (db.satnogs.org), CC BY-SA 4.0${edited ? `, last edited ${edited}` : ""}.` };
  }
  const named = (pass, id, name) => ({ ...pass, satcat_id: Number(id), name });   // one satellite's passes don't say whose they are
  // The passes of one alert, as the calendar takes them; null until they are worked out
  function passesOf(k) {
    if (!S.found[keyOf(k)]) return null;
    const all = S.found[keyOf(k)].filter((p) => (k === "radio" || !p.visible ? p.rise.t : p.vis.start.t) > fromMs + 600000);   // time to be reminded
    if (k === "radio") return all.filter((p) => p.peak.el >= RADIO_ANGLE).map((pass) => ({ pass: named(pass, option("radio"), optionWords("radio")), radio: listen(option("radio")) }));
    const good = all.filter((p) => p.visible && (k !== "iss" || p.stars >= Number(option("iss"))));
    return good.map((pass) => ({ pass: k === "iss" ? named(pass, C.iss, "The space station") : k === "own" ? named(pass, S.own.id, S.own.name) : pass, radio: null }));
  }
  function everyPass() {   // one entry a pass, though two alerts may name the same one
    const got = new Map();
    for (const k of over()) for (const x of passesOf(k) || []) { const id = `${x.pass.satcat_id}-${Math.round(x.pass.rise.t / 60000)}-${x.radio ? 1 : 0}`; if (!got.has(id)) got.set(id, x); }
    return [...got.values()];
  }
  const startOf = (x) => (x.radio ? x.pass.rise.t : core.moments(x.pass).first.t);
  const endDay = () => new Date(fromMs + DAYS * 86400000);

  function addPasses() {
    const text = core.passesCalendar(everyPass(), S.place.name, Date.now(), endDay().getTime());
    S.file = text;   // for the browser tests
    const url = URL.createObjectURL(new Blob([text], { type: "text/calendar;charset=utf-8" })), a = h("a", { href: url, download: "sattrack-passes.ics", hidden: true });
    document.body.append(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 10000);
    did("alerts_calendar");
    S.said = "added"; render();
  }

  // ---- the news --------------------------------------------------------------------------------------------------------------------
  const nameOf = (k) => { const n = C.names[k], o = option(k); return n.endsWith("-") ? n + o : o ? `${n}-${o}` : n; };
  const address = (kind) => `${location.host}/alerts/${news().map(nameOf).join("+")}.${kind}`;
  async function copy(kind) {
    const text = `${location.protocol}//${address(kind)}`;
    did("alerts_address");
    try { await navigator.clipboard.writeText(text); S.said = "copied"; } catch (e) { S.said = "nocopy"; }
    render();
  }
  // What an alert's own address holds now: its newest entry
  async function example(k) {
    const name = nameOf(k);
    if (name in S.eg) return;
    S.eg[name] = undefined;
    try {
      const doc = new DOMParser().parseFromString(await (await fetch(`/alerts/${name}.xml`)).text(), "text/xml"), e = doc.querySelector("entry");
      S.eg[name] = e ? { title: e.querySelector("title").textContent, body: e.querySelector("summary").textContent, at: new Date(e.querySelector("updated").textContent) } : null;
    } catch (e) { delete S.eg[name]; return; }
    render();
  }

  // ---- the panel --------------------------------------------------------------------------------------------------------------------
  const day = (d) => `${WEEK[d.getDay()]} ${d.getDate()} ${MONTHS[d.getMonth()]}`;
  const button = (id, text, onclick, cls = "al-btn") => h("button", { type: "button", id, class: cls, onclick }, text);
  const METHODS = [["apple", "Apple Calendar", "iPhone, iPad or Mac"], ["google", "Google Calendar", "Set up on a computer"], ["other", "Another calendar", "Outlook or any other"], ["reader", "Feed reader", "News as a list"]];
  function choose(withNews) {
    const on = method();
    return h("fieldset", { class: "al-methods" + (withNews ? "" : " is-list") }, h("legend", null, "Where do you want them?"), METHODS.filter(([k]) => withNews || k !== "reader").map(([k, name, what]) =>
      h("label", { class: "al-method" }, h("input", { type: "radio", name: "al-method", id: `al-to-${k}`, value: k, checked: k === on }), h("span", null, h("b", null, name), h("small", null, what)))));
  }
  const method = () => (S.method === "reader" && !news().length ? (apple() ? "apple" : "google") : S.method);
  const steps = (...items) => h("ol", { class: "al-steps" }, items.map((x) => h("li", null, x)));

  function passesPart(m) {
    const title = h("h3", null, m === "reader" ? "Passes over you, in a calendar" : "Passes over you");
    if (!S.place) {
      return h("section", { class: "al-way" }, title, h("p", null, "These depend on where you are. Your place stays in this browser."), button("al-set", "Set your place", () => openPlace("al-set"), "gd-go al-full"));
    }
    if (S.error) return h("section", { class: "al-way" }, title, h("p", { role: "alert" }, S.error));
    const waiting = over().some((k) => !passesOf(k)), all = waiting ? [] : everyPass();
    const from = [`${placeWords().replace(/^./, (c) => c.toUpperCase())}, in the next ${DAYS} days. `, button("al-place-change", "Change place", () => openPlace("al-place-change"), "al-text")];
    if (waiting) {
      return h("section", { class: "al-way" }, title, h("p", { role: "status" }, "Working out your passes…"), over().includes("bright") && !S.found.bright ? h("progress", { id: "al-working", max: "1", value: "0", "aria-label": "Satellites checked" }) : null,
               h("p", { class: "al-fine" }, from));
    }
    const none = over().filter((k) => !passesOf(k).length);
    const after = { apple: ["Open the file. Calendar offers to add the passes."], other: ["In Outlook, open Calendar, press Add calendar, then Upload from file. In another calendar, open the file."],
                    google: [steps("On a computer, open Google Calendar.", "In Settings, open Import & export.", "Select the file, then press Import.")] }[m === "reader" ? "other" : m];
    return h("section", { class: "al-way" }, title,
      all.length ? button("al-add", `Get ${many(all.length, "pass", "passes")} as a calendar file`, addPasses, "gd-go al-full") : null,
      h("p", { class: "al-fine" }, from),
      none.map((k) => h("p", { class: "al-none" }, k === "iss" && S.found[keyOf(k)].some((p) => p.visible) ? "The space station: no pass this good in these days. Choose fewer stars to see more."
        : k === "radio" ? `${optionWords("radio")}: no pass high enough in these days.` : k === "own" || k === "iss" ? `${k === "own" ? S.own.name : C.titles[k]}: no pass you can see in these days.` : `${C.titles[k]}: none in these days.`)),
      S.said === "added" ? h("div", { role: "status", id: "al-added", class: "al-done" }, h("b", null, "Your calendar file is ready."), h("div", null, after),
        h("p", null, `Each pass has a reminder 10 minutes before; some calendars use their own setting instead. The last entry, on ${day(endDay())}, reminds you to come back for more.`)) : null,
      all.length ? h("p", { class: "al-fine" }, h("b", null, "Kept: "), "nothing. The file is made in this browser.") : null);
  }
  function newsPart(m) {
    const kind = m === "reader" ? "xml" : "ics", done = S.said === "copied" ? h("p", { role: "status", id: "al-copied", class: "al-done" }, h("b", null, "Address copied."))
      : S.said === "nocopy" ? h("p", { role: "status", id: "al-copied", class: "al-done" }, "Your browser didn’t allow the copy. Select the address below and copy it.") : null;
    const take = (text) => button("al-copy", text, () => copy(kind), "gd-go al-full");
    const how = {
      apple: () => [h("a", { class: "gd-go al-full", id: "al-sub", href: `webcal://${address("ics")}`, onclick: () => did("alerts_address") }, "Subscribe in Apple Calendar"), h("p", null, "Calendar opens and asks you to subscribe.")],
      google: () => [take("Copy the calendar address"), done, steps("On a computer, open Google Calendar.", "Beside Other calendars, press Add other calendars, then From URL.", "Paste the address and press Add calendar.")],
      other: () => [take("Copy the calendar address"), done, h("p", null, "In Outlook, open Calendar, press Add calendar, then Subscribe from web, and paste it. In another calendar, look for a way to subscribe to an address.")],
      reader: () => [take("Copy the feed address"), done, h("p", null, "Paste it where your feed reader asks for a new feed.")],
    }[m]();
    return h("section", { class: "al-way" }, h("h3", null, "News"), how, h("p", { class: "al-addr", id: "al-addr" }, `${location.protocol}//${address(kind)}`),
      h("p", { class: "al-fine" }, m === "reader" ? "" : "New entries then appear by themselves. Your calendar decides whether they can remind you. ", "Apps look for news every few hours, so it can arrive late."),
      h("p", { class: "al-fine" }, h("b", null, "Kept: "), "nothing about you. The address names the alerts, not you. To stop, remove it from your calendar or reader."));
  }
  function message(when, title, body) {
    return h("li", { class: "al-msg" }, h("div", { class: "al-msg-top" }, h("span", null, "SatTrack"), when ? h("span", null, when) : null), h("b", null, title), h("span", null, body));
  }
  function arrives() {
    const out = [];
    for (const k of ticked()) {
      if (C.groups[k] === "you") {
        const x = S.place && !S.error && (passesOf(k) || []).slice().sort((a, b) => startOf(a) - startOf(b))[0];
        if (!x) continue;
        const m = x.radio ? { first: x.pass.rise, high: x.pass.peak } : core.moments(x.pass), t = new Date(startOf(x) - 600000), mins = Math.max(1, Math.round((x.radio ? (x.pass.set.t - x.pass.rise.t) / 1000 : x.pass.seconds) / 60));
        out.push(message(`${day(t)}, ${pad(t.getHours())}:${pad(t.getMinutes())}`, `${x.pass.name} passes ${core.overWords(S.place.name)} in 10 minutes`,
          x.radio ? `Listen on ${x.radio.listen}. Up to ${Math.round(m.high.el)}°, for ${mins} min.` : `Look ${core.word16(m.first.az)}. Up to ${Math.round(m.high.el)}°, for ${mins} min.`));
      } else {
        example(k);
        const e = S.eg[nameOf(k)];
        if (e) out.push(message(day(e.at), e.title, e.body));
        else if (e === null) out.push(message("", `${C.titles[k]}: nothing right now`, k === "launch" ? "A feed tells you the day before. A calendar lists every launch that has a date." : k === "fall" ? "You are told when something is." : "You are told when there is."));
      }
    }
    return out.length ? [h("h3", { class: "al-eg-h" }, "What arrives"), h("ul", { class: "al-msgs", id: "al-msgs" }, out)] : null;
  }
  function render() {
    const T = ticked(), first = suggested(), all = first.every((k) => S.ticks.has(k));
    for (const k of C.order) { const box = $(`al-${k}`); box.checked = S.ticks.has(k); box.closest(".al-row").classList.toggle("is-on", box.checked); }
    $("al-said").textContent = !S.kind ? "The likeliest alerts are then ticked for you. Or tick your own." : !all ? "The likeliest alerts are listed first. Tick any you want."
      : `${first.length === 1 ? "The likeliest alert is" : `The ${first.length} likeliest alerts are`} ticked for you. Change any of them.`;
    $("al-n").textContent = T.length;
    $("al-jump").hidden = !T.length;
    const from = $("al-from");
    if (from) from.replaceChildren(...(S.place ? [` ${placeWords()}`] : []));
    $("al-how-h").textContent = T.length ? `Get your ${many(T.length, "alert")}` : "Tick an alert to get it";
    const focus = document.activeElement && $("al-ways").contains(document.activeElement) ? document.activeElement.id : null, m = method();
    $("al-ways").replaceChildren(...(T.length ? [choose(!!news().length), over().length ? passesPart(m) : null, news().length ? newsPart(m) : null, arrives()].flat().filter(Boolean)
      : [h("p", null, "It arrives in your calendar or feed reader. No account and no email address.")]));
    if (focus && $(focus)) $(focus).focus({ preventScroll: true });
  }

  page.classList.add("is-live");
  if (window.IntersectionObserver) { watchPanel(); addEventListener("resize", watchPanel); }   // once the strip is drawn
  if (history.state && history.state.alertsPlace) history.replaceState(null, "");   // reloaded on the place screen
  addEventListener("pagehide", () => { if (main) { main.w.terminate(); main = null; ready = null; } for (const x of helpers) x.w.terminate(); helpers = []; });
  addEventListener("pageshow", (e) => { if (e.persisted) { S.busy.clear(); work(); } });
  work();
  render();
})();

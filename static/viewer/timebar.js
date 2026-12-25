// SatTrack viewer: the time bar (roadmap 3.15 and 3.5's time controls; decisions D-065 and D-070).
//
// Loaded by static/viewer/viewer.js alongside Cesium. A slim strip of its own under the globe, above the credits. One
// row, like a media player (owner, 30 Nov-1 Dec 2026):
//   [skip back a day] [pause/play] [skip forward a day]  LIVE  1 Dec 2026 01:14:02 UTC ^          [>> Speed 1× v]
// and, under it, rows that open and fold:
//   - away from live: how far from now, that positions are estimates, and "Back to live";
//   - Speed (the fast-forward button): 1×, 10×, 100×, 1000×;
//   - the tape (the clock is its button; a skip opens it too): a strip marked in clock times that slides under a
//     fixed pointer, from one day before now to one day after, with UTC / Local beside it.
// The clock itself belongs to the viewer (timeState(), setPlaying(), setRate(), seek(), goLive() in viewer.js): this
// file only draws it and passes on what the visitor asks for.
//
// - The globe's canvas ends above the bar (viewer.css), so no dot, hover label or orbit line is ever under it and
//   pointing at the bar never points at a satellite (owner, 29 Nov 2026). Rows that open push the globe up (D-065).
// - LIVE and not live differ in words (LIVE / PAUSED / NOT LIVE) and in the mark's shape (filled / hollow / two
//   bars), not only in colour. Away from live the bar says how far the time shown is from now and that the positions
//   are estimates: they are worked out from the latest orbit data, forwards or backwards. Nothing is a recording.
// - A skip moves exactly a day from the time shown ("same time tomorrow"), kept within a day of now; landing within
//   ten minutes of now is live again. A skip opens the tape, so moving through time always shows where you are; only
//   the clock folds it (owner, 1 Dec 2026).
// - The tape: 1 hour = 120 px, marks every 15 minutes, labelled at whole hours in the zone shown (the date at
//   midnight), a line at "now", hatching beyond a day either side. Drag (mouse, finger or pen) or keys: arrows 15 min,
//   Page Up / Page Down an hour. A drag snaps to 5 minutes when let go; within ten minutes of now is live again.
// - A play speed the device cannot keep up with is lowered by the viewer (the keep-up guard); the Speed button shows
//   the speed actually playing, in the warning colour, with what it was lowered from in its tooltip.
// - The clock text is not a live region (it would be read out every second); changes of state (paused, a new speed,
//   a skip, back to live, the end of the range) go to a polite status line that only screen readers get.
// - Native buttons; the tape is a focusable role="slider" with its value in words.
// - With "reduce motion" asked for, the 100x and 1000x speeds are not offered.
// - UTC by default; Local shows the device's time instead (remembered by the browser).
// - Colours, type and spacing come from the design tokens. Every string goes in with textContent.

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const ZONE_KEY = "sattrack-time-zone";       // "utc" or "local", remembered by the browser
const LIVE_DRIFT_MS = 1500;                  // live is put back on the wall clock beyond this (e.g. after sleep)
const MIN = 60000, HOUR = 3600000, DAY = 86400000;
const SNAP_LIVE_MS = 10 * MIN;               // a skip or a drag that ends this close to now goes back to live
const PX_PER_MIN = 2;                        // the tape: 1 hour = 120 px
const ESTIMATE = "Positions at this time are estimates, worked out from the latest orbit data. " +
                 "They are less exact the further the time is from now.";
const SVG = "http://www.w3.org/2000/svg";
const pad = (n) => String(n).padStart(2, "0");
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text; return e; };

// Icons, drawn here (no strings parsed as markup): [tag, attributes] in a 16 or 24 unit box
const ICONS = {
  play: [16, [["path", { d: "M4.5 2.8v10.4L13 8z", fill: "currentColor" }]]],
  pause: [16, [["rect", { x: 3.5, y: 2.8, width: 3.2, height: 10.4, rx: 0.8, fill: "currentColor" }],
               ["rect", { x: 9.3, y: 2.8, width: 3.2, height: 10.4, rx: 0.8, fill: "currentColor" }]]],
  speed: [16, [["path", { d: "M1.5 3.5v9L7.5 8zM8 3.5v9L14 8z", fill: "currentColor" }]]],
  caret: [10, [["path", { d: "M2 3.5l3 3 3-3", fill: "none", stroke: "currentColor", "stroke-width": 1.6,
                          "stroke-linecap": "round", "stroke-linejoin": "round" }]]],
  back: [24, [["path", { d: "M5.2 8.2A8 8 0 1 1 4 12M4.6 3.6v4.8h4.8", fill: "none", stroke: "currentColor",
                         "stroke-width": 1.7, "stroke-linecap": "round", "stroke-linejoin": "round" }],
              ["text", { x: 12.6, y: 15.6, "text-anchor": "middle", "font-size": 8.4, "font-weight": 700, fill: "currentColor" }, "1d"]]],
  forward: [24, [["path", { d: "M18.8 8.2A8 8 0 1 0 20 12M19.4 3.6v4.8h-4.8", fill: "none", stroke: "currentColor",
                            "stroke-width": 1.7, "stroke-linecap": "round", "stroke-linejoin": "round" }],
                 ["text", { x: 11.4, y: 15.6, "text-anchor": "middle", "font-size": 8.4, "font-weight": 700, fill: "currentColor" }, "1d"]]],
  zone: [16, [["circle", { cx: 8, cy: 8, r: 6.3, fill: "none", stroke: "currentColor", "stroke-width": 1.4 }],
              ["ellipse", { cx: 8, cy: 8, rx: 2.7, ry: 6.3, fill: "none", stroke: "currentColor", "stroke-width": 1.4 }],
              ["path", { d: "M1.9 6h12.2M1.9 10h12.2", fill: "none", stroke: "currentColor", "stroke-width": 1.4 }]]],
};
function icon(name, cls) {
  const [box, parts] = ICONS[name];
  const s = document.createElementNS(SVG, "svg");
  s.setAttribute("viewBox", `0 0 ${box} ${box}`);
  s.setAttribute("aria-hidden", "true");
  s.setAttribute("focusable", "false");
  s.setAttribute("class", `sattrack-timebar-icon${cls ? ` ${cls}` : ""}`);
  for (const [tag, attrs, text] of parts) {
    const p = document.createElementNS(SVG, tag);
    for (const [k, v] of Object.entries(attrs)) p.setAttribute(k, String(v));
    if (text) p.textContent = text;
    s.append(p);
  }
  return s;
}

// The parts of a time, in UTC or in the device's zone
function parts(ms, local) {
  const d = new Date(ms);
  return local ? { y: d.getFullYear(), mo: d.getMonth(), d: d.getDate(), h: d.getHours(), mi: d.getMinutes(), s: d.getSeconds() }
               : { y: d.getUTCFullYear(), mo: d.getUTCMonth(), d: d.getUTCDate(), h: d.getUTCHours(), mi: d.getUTCMinutes(), s: d.getUTCSeconds() };
}

// "29 Nov 2026 02:44:52" in UTC, or in the device's time zone
export function clockText(ms, local) {
  const p = parts(ms, local);
  return `${p.d} ${MONTHS[p.mo]} ${p.y} ${pad(p.h)}:${pad(p.mi)}:${pad(p.s)}`;
}

// The device's zone as an offset from UTC: "UTC+1", "UTC-3:30"
export function zoneText(ms) {
  const m = -new Date(ms).getTimezoneOffset(), a = Math.abs(m);
  return `UTC${m < 0 ? "-" : "+"}${Math.floor(a / 60)}${a % 60 ? `:${pad(a % 60)}` : ""}`;
}

// "2 h 14 min ahead of now", "35 s behind now"
export function offsetText(offsetMs) {
  const s = Math.round(Math.abs(offsetMs) / 1000), side = offsetMs < 0 ? "behind now" : "ahead of now";
  let size;
  if (s < 60) size = `${s} s`;
  else if (s < 3600) size = `${Math.round(s / 60)} min`;
  else if (s < 86400 - 30) { const m = Math.round(s / 60); size = `${Math.floor(m / 60)} h ${m % 60} min`; }
  else size = "1 day";
  return `${size} ${side}`;
}

const speedWords = (rate) => (rate === 1 ? "Real speed" : `${rate.toLocaleString()} times real speed`);

function button(cls, id, label) {
  const b = el("button", `sattrack-timebar-btn ${cls}`);
  b.type = "button"; b.id = id;
  if (label) b.setAttribute("aria-label", label);
  return b;
}

export class TimeBar {
  constructor(viewer, S) {
    this.v = viewer;
    this.S = S;
    this.local = false;
    try { this.local = localStorage.getItem(ZONE_KEY) === "local"; } catch (e) { /* not remembered */ }
    const reduce = !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
    this.rates = reduce ? viewer.timeRates.filter((r) => r <= 10) : viewer.timeRates;
    this.rangeMs = viewer.timeRangeMs;
    this.open = { speed: false, tape: false };   // every row starts folded, on every device (D-070)
    this.drag = null;
    this.build();
    this.onTime = (e) => { this.announce(e.detail); this.tick(); };
    window.addEventListener("sattrack-time", this.onTime);
    // The bar's and the credits' heights, for the canvas above them and everything that sits on top (the card, the
    // pill, the filter drawer)
    this.sizes = new ResizeObserver(() => this.measure());
    this.sizes.observe(this.bar);
    const credits = viewer.container.querySelector(".sattrack-viewer-credits");
    if (credits) this.sizes.observe(credits);
    viewer.container.classList.add("has-timebar");
    document.body.classList.add("st-has-timebar");
    this.measure();
    S.timebar = { rates: this.rates, open: { ...this.open } };
    this.tick();
  }

  build() {
    const bar = this.bar = el("div", "sattrack-timebar");
    bar.id = "sattrack-timebar";
    bar.setAttribute("role", "group");
    bar.setAttribute("aria-label", "Time shown on the globe");

    // The player row
    const main = el("div", "sattrack-timebar-main");
    const back = this.backBtn = button("sattrack-timebar-skip", "sattrack-time-back", "Back one day");
    back.append(icon("back"));
    back.addEventListener("click", () => this.skip(-1));
    const play = this.playBtn = button("sattrack-timebar-play", "sattrack-time-play", "Pause");
    play.addEventListener("click", () => this.v.setPlaying(!this.v.timeState().playing));
    const fwd = this.fwdBtn = button("sattrack-timebar-skip", "sattrack-time-forward", "Forward one day");
    fwd.append(icon("forward"));
    fwd.addEventListener("click", () => this.skip(1));
    const badge = el("span", "sattrack-timebar-badge");
    const mark = el("span", "sattrack-timebar-mark");
    mark.setAttribute("aria-hidden", "true");
    this.badgeText = el("span", "sattrack-timebar-state", "LIVE");
    badge.append(mark, this.badgeText);
    // The clock is the tape's button: "tap the time to change it" (owner's choice of T6b, 1 Dec 2026)
    const clockBtn = this.clockBtn = button("sattrack-timebar-clockbtn", "sattrack-time-clock");
    clockBtn.setAttribute("aria-expanded", "false");
    const words = el("span", "sattrack-timebar-clockwords");
    const date = el("span", "sattrack-timebar-date");
    this.dateText = el("span", "sattrack-timebar-day");
    this.yearText = el("span", "sattrack-timebar-year");
    this.zoneText = el("span", "sattrack-timebar-zone", "UTC");
    date.append(this.dateText, this.yearText, el("span", "sattrack-timebar-dot", " · "), this.zoneText);
    this.clock = el("time", "sattrack-timebar-clock");
    words.append(date, this.clock);
    clockBtn.append(words, icon("caret", "sattrack-timebar-caret"));
    clockBtn.addEventListener("click", () => this.setOpen("tape", !this.open.tape));
    // Away from live: how far, estimated, and back to live (its own line on a phone)
    const away = this.away = el("span", "sattrack-timebar-away");
    away.hidden = true;
    this.offset = el("span", "sattrack-timebar-offset");
    this.offset.title = ESTIMATE;
    const now = this.nowBtn = button("sattrack-timebar-now", "sattrack-time-now");
    now.textContent = "Back to live";
    now.addEventListener("click", () => { this.v.goLive(); this.playBtn.focus(); });
    away.append(this.offset, now);
    const speed = this.speedBtn = button("sattrack-timebar-toggle", "sattrack-time-speed");
    speed.setAttribute("aria-expanded", "false");
    this.speedVal = el("span", "sattrack-timebar-val", "1×");
    speed.append(icon("speed"), el("span", "sattrack-timebar-word", "Speed"), this.speedVal, icon("caret", "sattrack-timebar-caret"));
    speed.addEventListener("click", () => this.setOpen("speed", !this.open.speed));
    main.append(back, play, fwd, badge, clockBtn, away, speed);

    // Speed: the play speeds
    const speedRow = this.speedRow = el("div", "sattrack-timebar-row sattrack-timebar-speeds");
    speedRow.id = "sattrack-timebar-speeds";
    speedRow.hidden = true;
    speed.setAttribute("aria-controls", speedRow.id);
    const speeds = el("div", "sattrack-timebar-rates");
    speeds.setAttribute("role", "group"); speeds.setAttribute("aria-label", "Play speed");
    this.rateBtns = this.rates.map((r) => {
      const b = button("sattrack-timebar-rate", `sattrack-time-rate-${r}`, speedWords(r));
      b.textContent = `${r}×`;
      b.addEventListener("click", () => this.v.setRate(r));
      speeds.append(b);
      return [r, b];
    });
    speedRow.append(el("span", "sattrack-timebar-label", "Speed"), speeds);

    // The tape, and UTC / Local
    const tapeRow = this.tapeRow = el("div", "sattrack-timebar-row sattrack-timebar-taperow");
    tapeRow.id = "sattrack-timebar-tape-row";
    tapeRow.hidden = true;
    clockBtn.setAttribute("aria-controls", tapeRow.id);
    const tape = this.tape = el("div", "sattrack-timebar-tape");
    tape.id = "sattrack-time-tape";
    tape.tabIndex = 0;
    tape.setAttribute("role", "slider");
    tape.setAttribute("aria-label", "Time shown: drag, or use the arrow keys, to move it");
    tape.setAttribute("aria-valuemin", String(-this.rangeMs / MIN));
    tape.setAttribute("aria-valuemax", String(this.rangeMs / MIN));
    this.strip = el("div", "sattrack-timebar-strip");
    const needle = el("div", "sattrack-timebar-needle");
    tape.append(this.strip, needle, el("div", "sattrack-timebar-fade"));
    this.bindTape();
    const zone = el("div", "sattrack-timebar-zones");
    zone.setAttribute("role", "group"); zone.setAttribute("aria-label", "Show times in");
    const utc = this.utcBtn = button("sattrack-timebar-zonebtn", "sattrack-time-zone-utc");
    utc.textContent = "UTC";
    utc.addEventListener("click", () => this.setLocal(false));
    const local = this.localBtn = button("sattrack-timebar-zonebtn", "sattrack-time-zone-local");
    this.localZone = el("span", "sattrack-timebar-muted");
    local.append(document.createTextNode("Local "), this.localZone);
    local.addEventListener("click", () => this.setLocal(true));
    zone.append(icon("zone"), utc, local);
    tapeRow.append(tape, zone);

    this.status = el("span", "visually-hidden");
    this.status.setAttribute("role", "status");
    bar.append(main, speedRow, tapeRow, this.status);
    this.v.container.append(bar);
  }

  // The heights go on <body> as CSS variables; when they change, the canvas above changes size, and Cesium, which
  // draws only when asked (D-052), is asked to draw
  measure() {
    const credits = this.v.container.querySelector(".sattrack-viewer-credits");
    const c = credits ? Math.ceil(credits.getBoundingClientRect().height) : 0;
    const b = Math.ceil(this.bar.getBoundingClientRect().height);
    if (!b) return;   // not laid out (another tab is open)
    document.body.style.setProperty("--st-credits-h", `${c}px`);
    document.body.style.setProperty("--st-timebar-h", `${b}px`);
    this.S.timebarHeights = { credits: c, bar: b };
    const w = this.v.widget;
    if (w && !w.isDestroyed()) { w.resize(); w.scene.requestRender(); }
  }

  setOpen(row, open) {
    this.open[row] = open;
    const [btn, body] = row === "speed" ? [this.speedBtn, this.speedRow] : [this.clockBtn, this.tapeRow];
    btn.setAttribute("aria-expanded", String(open));
    body.hidden = !open;
    // Tracker pick B (D-121): one time chip, pause, LIVE and the time; tapping the time opens the rest, a day back
    // and forward, the date and the speed (viewer.css hides them while the chip is closed)
    this.bar.classList.toggle("is-expanded", !!(this.open.tape || this.open.speed));
    this.S.timebar.open = { ...this.open };
    if (row === "tape" && open) this.ticks = null;   // drawn afresh for the time now
    this.tick();
  }

  setLocal(local) {
    this.local = local;
    try { localStorage.setItem(ZONE_KEY, local ? "local" : "utc"); } catch (e) { /* not remembered */ }
    this.ticks = null;
    this.tick();
    this.say(local ? `Showing your local time, ${zoneText(this.v.simTime())}` : "Showing UTC");
  }

  // Move the time shown to `ms` (kept within the range); close enough to now is live again
  moveTo(ms, snapMs) {
    const now = this.v.wallNow();
    const t = Math.max(now - this.rangeMs, Math.min(now + this.rangeMs, ms));
    if (Math.abs(t - now) <= snapMs) this.v.goLive();
    else this.v.seek(t);
  }

  // A day back or forward from the time shown; opens the tape, so you see where you landed (owner, 1 Dec 2026)
  skip(direction) {
    this.setOpen("tape", true);
    this.skipped = direction;
    this.moveTo(this.v.simTime() + direction * DAY, SNAP_LIVE_MS);
  }

  bindTape() {
    const tape = this.tape;
    const at = (e) => {
      const zoom = parseFloat(getComputedStyle(this.bar).zoom) || 1;   // CSS zoom (raised text) scales the strip too
      return this.drag.ms - (e.clientX - this.drag.x) / zoom / PX_PER_MIN * MIN;
    };
    tape.addEventListener("pointerdown", (e) => {
      if (e.button !== 0) return;
      tape.setPointerCapture(e.pointerId);
      tape.classList.add("is-dragging");
      this.drag = { x: e.clientX, ms: this.v.simTime(), id: e.pointerId, moved: false };
    });
    tape.addEventListener("pointermove", (e) => {
      if (!this.drag || e.pointerId !== this.drag.id) return;
      const t = at(e);
      if (Math.abs(e.clientX - this.drag.x) < 3 && !this.drag.moved) return;   // a tap is not a drag
      this.drag.moved = true;
      this.drag.target = t;
      if (!this.drag.frame) {   // one seek per frame however fast the pointer moves
        this.drag.frame = requestAnimationFrame(() => {
          if (!this.drag) return;
          this.drag.frame = 0;
          const now = this.v.wallNow();
          this.v.seek(Math.max(now - this.rangeMs, Math.min(now + this.rangeMs, this.drag.target)));
        });
      }
    });
    const end = (e) => {
      if (!this.drag || e.pointerId !== this.drag.id) return;
      const d = this.drag;
      this.drag = null;
      tape.classList.remove("is-dragging");
      if (d.frame) cancelAnimationFrame(d.frame);
      if (!d.moved) return;
      const now = this.v.wallNow(), five = 5 * MIN;
      this.moveTo(now + Math.round((d.target - now) / five) * five, SNAP_LIVE_MS);   // snap to 5 minutes
    };
    tape.addEventListener("pointerup", end);
    tape.addEventListener("pointercancel", end);
    tape.addEventListener("keydown", (e) => {
      const step = { ArrowLeft: -15 * MIN, ArrowRight: 15 * MIN, ArrowDown: -15 * MIN, ArrowUp: 15 * MIN,
                     PageDown: -HOUR, PageUp: HOUR }[e.key];
      if (!step) return;
      e.preventDefault();
      this.moveTo(this.v.simTime() + step, MIN / 2);
    });
  }

  say(text) { this.status.textContent = text; }

  announce(why) {
    const st = this.v.timeState();
    const lowered = st.rate < st.wanted ? `. Playing at ${st.rate.toLocaleString()} times, the fastest this device can keep smooth` : "";
    const follow = this.S.followReleased !== this.followSeen ? ". Follow switched off: it works up to 100 times speed" : "";
    this.followSeen = this.S.followReleased;
    const skipped = this.skipped;
    this.skipped = 0;
    if (why === "live") this.say(skipped ? "Live again" : "Live");
    else if (why === "pause") this.say(`Paused, ${offsetText(st.offsetMs)}. Positions are estimates`);
    else if (why === "play") this.say(`Playing, ${offsetText(st.offsetMs)}. Positions are estimates`);
    else if (why === "rate") this.say(speedWords(st.wanted) + lowered + follow);
    else if (why === "guard") this.say(st.rate < st.wanted ? `Slowed to ${st.rate.toLocaleString()} times real speed, the fastest this device can keep smooth`
                                                           : speedWords(st.rate));
    else if (why === "end") this.say("Paused at the end of the range, one day ahead of now");
    else if (why === "seek" && skipped) this.say(`${skipped < 0 ? "Back" : "Forward"} one day: ${offsetText(st.offsetMs)}. Positions are estimates`);
    // other seeks: the tape reads out its own value
  }

  // Draw the state, then come back just after the next second of the time shown (ten times a second at most)
  tick() {
    clearTimeout(this.timer);
    if (this.v.destroyed) return;
    let st = this.v.timeState();
    if (st.live && Math.abs(st.offsetMs) > LIVE_DRIFT_MS) { this.v.setClock(this.v.wallNow()); st = this.v.timeState(); }
    this.render(st);
    let delay = st.playing ? Math.max(100, (1000 - (((st.ms % 1000) + 1000) % 1000)) / st.rate + 15) : 500;
    if (this.open.tape && st.playing) delay = Math.min(delay, 100);   // the tape slides smoothly at fast speeds
    this.timer = setTimeout(() => this.tick(), delay);
  }

  render(st) {
    const state = st.live ? "live" : (st.playing ? "shifted" : "paused");
    this.bar.dataset.state = state;
    this.badgeText.textContent = { live: "LIVE", shifted: "NOT LIVE", paused: "PAUSED" }[state];
    const p = parts(st.ms, this.local);
    const day = `${p.d} ${MONTHS[p.mo]}`, year = ` ${p.y}`, hms = `${pad(p.h)}:${pad(p.mi)}:${pad(p.s)}`;
    if (this.dateText.textContent !== day) this.dateText.textContent = day;
    if (this.yearText.textContent !== year) this.yearText.textContent = year;
    if (this.clock.textContent !== hms) this.clock.textContent = hms;
    this.clock.dateTime = new Date(st.ms).toISOString().slice(0, 19) + "Z";
    const zone = this.local ? zoneText(st.ms) : "UTC";
    if (this.zoneText.textContent !== zone) this.zoneText.textContent = zone;
    this.S.timebar.text = `${this.badgeText.textContent} · ${clockText(st.ms, this.local)} ${zone}`;
    this.clockBtn.setAttribute("aria-label", `${clockText(st.ms, this.local)} ${zone}. ` +
      (this.open.tape ? "Hide the time tape" : "Change the time shown"));
    this.utcBtn.setAttribute("aria-pressed", String(!this.local));
    this.localBtn.setAttribute("aria-pressed", String(this.local));
    const localZone = zoneText(st.ms);
    if (this.localZone.textContent !== localZone) this.localZone.textContent = localZone;
    // Away from live: how far from now and that these are estimates. The speed is on the Speed button only, so the
    // line stays short enough for Speed to keep its place in the bar (owner, 25 Dec 2026)
    const away = `${offsetText(st.offsetMs)} · estimated`;
    this.away.hidden = st.live;
    if (!st.live && this.offset.textContent !== away) this.offset.textContent = away;
    const play = st.playing ? "pause" : "play";
    if (this.playBtn.dataset.icon !== play) {
      this.playBtn.replaceChildren(icon(play));
      this.playBtn.dataset.icon = play;
      this.playBtn.setAttribute("aria-label", st.playing ? "Pause" : "Play");
    }
    for (const [r, b] of this.rateBtns) b.setAttribute("aria-pressed", String(r === st.wanted));
    // The Speed button shows the speed actually playing; lowered by the keep-up guard, it says so in the warning colour
    // and in its tooltip (and the hint over the globe), so the bar needs no second line for it
    const slowed = st.playing && st.rate < st.wanted;
    const val = `${slowed ? st.rate : st.wanted}×`;
    if (this.speedVal.textContent !== val) this.speedVal.textContent = val;
    this.speedBtn.classList.toggle("is-slowed", slowed);
    const why = slowed ? `Slowed from ${st.wanted.toLocaleString()}×, the fastest this device can keep smooth` : "";
    if (this.speedBtn.title !== why) this.speedBtn.title = why;
    this.speedBtn.setAttribute("aria-label", `Speed: ${speedWords(slowed ? st.rate : st.wanted)}` +
      `${slowed ? `, slowed from ${st.wanted.toLocaleString()} times` : ""}. ${this.open.speed ? "Hide" : "Show"} the speeds`);
    // A skip that would only run into the end of the range is greyed out
    const edge = this.rangeMs - 5 * MIN;
    this.backBtn.disabled = st.offsetMs <= -edge;
    this.fwdBtn.disabled = st.offsetMs >= edge;
    const minutes = Math.round(st.offsetMs / MIN);
    this.tape.setAttribute("aria-valuenow", String(st.live ? 0 : minutes));
    this.tape.setAttribute("aria-valuetext", st.live ? "Now (live)" : `${offsetText(st.offsetMs)}, ${clockText(st.ms, this.local)} ${zone}, estimated positions`);
    if (this.open.tape) this.drawTape(st);
  }

  // The tape's strip is laid out once around a whole hour (T0) and slid so the time shown sits under the pointer.
  // Drawn again when opened, when the zone changes, or when "now" has moved more than half a day from T0.
  drawTape(st) {
    const now = this.v.wallNow();
    if (!this.ticks || Math.abs(now - this.ticks.t0) > DAY / 2) this.ticks = this.layTicks(now);
    const x = (t) => (t - this.ticks.t0) / MIN * PX_PER_MIN;
    this.strip.style.transform = `translateX(${-x(st.ms)}px)`;
    this.ticks.now.style.left = `${x(now)}px`;
    this.ticks.before.style.left = `${x(now - this.rangeMs) - 4000}px`;
    this.ticks.after.style.left = `${x(now + this.rangeMs)}px`;
  }

  layTicks(now) {
    const t0 = Math.floor(now / HOUR) * HOUR, strip = this.strip;
    strip.replaceChildren();
    const reach = this.rangeMs + DAY / 2 + HOUR;   // the range, plus half a day of drift before it is laid again
    for (let t = t0 - reach; t <= t0 + reach; t += 15 * MIN) {
      const p = parts(t, this.local), left = `${(t - t0) / MIN * PX_PER_MIN}px`;
      const hour = p.mi === 0;
      const mark = el("i", hour ? "sattrack-timebar-hour" : "sattrack-timebar-quarter");
      mark.style.left = left;
      strip.append(mark);
      if (hour) {
        const label = el("b", p.h === 0 ? "sattrack-timebar-midnight" : "", p.h === 0 ? `${p.d} ${MONTHS[p.mo]}` : `${pad(p.h)}:00`);
        label.style.left = left;
        strip.append(label);
      }
    }
    const before = el("span", "sattrack-timebar-beyond"), after = el("span", "sattrack-timebar-beyond");
    const nowLine = el("i", "sattrack-timebar-nowline");
    strip.append(before, after, nowLine);
    return { t0, now: nowLine, before, after };
  }

  destroy() {
    clearTimeout(this.timer);
    window.removeEventListener("sattrack-time", this.onTime);
    this.sizes.disconnect();
    document.body.classList.remove("st-has-timebar");
    for (const name of ["--st-credits-h", "--st-timebar-h"]) document.body.style.removeProperty(name);
  }
}

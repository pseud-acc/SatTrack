// SatTrack viewer: the time bar. PROTOTYPE for a design spike (roadmap 3.15 "live clock bar" and 3.5's time
// controls; proposed D-065). Not a shipped feature: static/viewer/viewer.js loads this file only when the page is
// opened with ?timebar=clock, ?timebar=rates or ?timebar=full. Without that, nothing here runs.
//
// A slim strip along the bottom of the globe, above the credits:
//   clock  the state (LIVE), the date and the time shown, updated on the second (option A)
//   rates  the clock, a UTC / local time switch, Pause / Play, play speeds and "Back to live" (option B)
//   full   rates plus a slider reaching one day before and after now (option C; D-020)
// The clock itself belongs to the viewer (timeState(), setPlaying(), setRate(), seek(), goLive() in viewer.js): this
// file only draws it and passes on what the visitor asks for.
//
// - LIVE and not live differ in words (LIVE / PAUSED / NOT LIVE) and in the mark's shape (filled / hollow), not only
//   in colour. Away from live the bar says how far the time shown is from now and that positions are estimates.
// - The clock text is not a live region (it would be read out every second); changes of state (paused, a new speed,
//   back to live, the end of the range) go to a polite status line that only screen readers get.
// - Native buttons and a native range input: keyboard and focus work as the browser's do.
// - With "reduce motion" asked for, the 100x and 1000x speeds are not offered.
// - On phones the controls fold behind a "Time controls" button, so the bar stays one line until asked.
// - Colours, type and spacing come from the design tokens. Every string goes in with textContent.

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const ZONE_KEY = "sattrack-time-zone";       // "utc" or "local", remembered by the browser
const LIVE_DRIFT_MS = 1500;                  // live is put back on the wall clock beyond this (e.g. after sleep)
const SNAP_MIN = 10;                         // dragging the slider this close to the middle goes back to live
const ESTIMATE = "Worked out from the latest orbit data. Positions are less exact the further the time is from now.";
const pad = (n) => String(n).padStart(2, "0");
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text; return e; };

// "29 Nov 2026 02:44:52" in UTC, or in the device's time zone
export function clockText(ms, local) {
  const d = new Date(ms);
  return local
    ? `${d.getDate()} ${MONTHS[d.getMonth()]} ${d.getFullYear()} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`
    : `${d.getUTCDate()} ${MONTHS[d.getUTCMonth()]} ${d.getUTCFullYear()} ${pad(d.getUTCHours())}:${pad(d.getUTCMinutes())}:${pad(d.getUTCSeconds())}`;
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

export class TimeBar {
  constructor(viewer, S, mode) {
    this.v = viewer;
    this.S = S;
    this.mode = mode;
    this.local = false;
    try { this.local = mode !== "clock" && localStorage.getItem(ZONE_KEY) === "local"; } catch (e) { /* not remembered */ }
    const reduce = !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
    this.rates = reduce ? viewer.timeRates.filter((r) => r <= 10) : viewer.timeRates;
    this.rangeMs = viewer.timeRangeMs;
    this.dragging = false;
    this.build();
    this.onTime = (e) => { this.announce(e.detail); this.tick(); };
    window.addEventListener("sattrack-time", this.onTime);
    // The bar's and the credits' heights, for everything that sits above them (the card, the pill, the drawer)
    this.sizes = new ResizeObserver(() => this.measure());
    this.sizes.observe(this.bar);
    const credits = viewer.container.querySelector(".sattrack-viewer-credits");
    if (credits) this.sizes.observe(credits);
    viewer.container.classList.add("has-timebar");
    document.body.classList.add("st-has-timebar");
    this.measure();
    S.timebar = { mode, rates: this.rates };
    this.tick();
  }

  build() {
    const bar = this.bar = el("div", "sattrack-timebar");
    bar.id = "sattrack-timebar";
    bar.dataset.mode = this.mode;
    bar.setAttribute("role", "group");
    bar.setAttribute("aria-label", "Time shown on the globe");
    const main = el("div", "sattrack-timebar-main");
    const badge = el("span", "sattrack-timebar-badge");
    const mark = el("span", "sattrack-timebar-mark");
    mark.setAttribute("aria-hidden", "true");
    this.badgeText = el("span", "sattrack-timebar-state", "LIVE");
    badge.append(mark, this.badgeText);
    this.clock = el("time", "sattrack-timebar-clock");
    this.zoneLabel = el("span", "sattrack-timebar-zone", "UTC");
    main.append(badge, this.clock, this.zoneLabel);
    this.offset = el("span", "sattrack-timebar-offset");
    this.offset.title = ESTIMATE;
    this.offset.hidden = true;
    this.status = el("span", "visually-hidden");
    this.status.setAttribute("role", "status");
    bar.append(main);
    if (this.mode !== "clock") {
      // UTC or the device's time: the zone label becomes a button that switches between them
      const zone = this.zoneBtn = el("button", "sattrack-timebar-zone sattrack-timebar-btn", "UTC");
      zone.type = "button"; zone.id = "sattrack-time-zone";
      zone.addEventListener("click", () => this.setLocal(!this.local));
      this.zoneLabel.replaceWith(zone);
      this.zoneLabel = zone;
      main.append(this.offset);
      const controls = this.controls = el("div", "sattrack-timebar-controls");
      controls.id = "sattrack-timebar-controls";
      const play = this.playBtn = el("button", "sattrack-timebar-btn sattrack-timebar-play", "Pause");
      play.type = "button"; play.id = "sattrack-time-play";
      play.addEventListener("click", () => this.v.setPlaying(!this.v.timeState().playing));
      const speeds = el("div", "sattrack-timebar-rates");
      speeds.setAttribute("role", "group"); speeds.setAttribute("aria-label", "Play speed");
      this.rateBtns = this.rates.map((r) => {
        const b = el("button", "sattrack-timebar-btn sattrack-timebar-rate", `${r}×`);
        b.type = "button"; b.id = `sattrack-time-rate-${r}`;
        b.setAttribute("aria-label", r === 1 ? "Real speed" : `${r.toLocaleString()} times real speed`);
        b.addEventListener("click", () => this.v.setRate(r));
        speeds.append(b);
        return [r, b];
      });
      controls.append(play, speeds);
      if (this.mode === "full") {
        const wrap = el("div", "sattrack-timebar-scrub");
        const s = this.slider = el("input", "sattrack-timebar-slider");
        const minutes = this.rangeMs / 60000;
        s.type = "range"; s.id = "sattrack-time-scrub"; s.min = String(-minutes); s.max = String(minutes); s.step = "1";
        s.value = "0";
        s.setAttribute("aria-label", "Time shown, from one day before now to one day after");
        s.addEventListener("pointerdown", () => { this.dragging = true; });
        const up = () => { this.dragging = false; };
        s.addEventListener("pointerup", up); s.addEventListener("pointercancel", up); s.addEventListener("blur", up);
        s.addEventListener("input", () => {
          const m = Number(s.value);
          if (m === 0 || (this.dragging && Math.abs(m) <= SNAP_MIN)) this.v.goLive();
          else this.v.seek(this.v.wallNow() + m * 60000);
        });
        wrap.append(el("span", "sattrack-timebar-end", "−1 day"), s, el("span", "sattrack-timebar-end", "+1 day"));
        controls.append(wrap);
      }
      const now = this.nowBtn = el("button", "sattrack-timebar-btn sattrack-timebar-now", "Back to live");
      now.type = "button"; now.id = "sattrack-time-now"; now.hidden = true;
      now.addEventListener("click", () => { this.v.goLive(); this.playBtn.focus(); });
      controls.append(now);
      // Phones: the controls fold away behind this button (CSS shows it only on narrow screens)
      const more = this.moreBtn = el("button", "sattrack-timebar-btn sattrack-timebar-more", "Time controls");
      more.type = "button"; more.id = "sattrack-time-more";
      more.setAttribute("aria-expanded", "false"); more.setAttribute("aria-controls", controls.id);
      more.addEventListener("click", () => {
        const open = !bar.classList.contains("is-open");
        bar.classList.toggle("is-open", open);
        more.setAttribute("aria-expanded", String(open));
        this.S.timebar.open = open;
      });
      main.append(more);
      bar.append(controls);
    }
    bar.append(this.status);
    this.v.container.append(bar);
  }

  measure() {
    const credits = this.v.container.querySelector(".sattrack-viewer-credits");
    const c = credits ? Math.ceil(credits.getBoundingClientRect().height) : 0;
    const b = Math.ceil(this.bar.getBoundingClientRect().height);
    document.body.style.setProperty("--st-credits-h", `${c}px`);
    document.body.style.setProperty("--st-timebar-h", `${b}px`);
  }

  setLocal(local) {
    this.local = local;
    try { localStorage.setItem(ZONE_KEY, local ? "local" : "utc"); } catch (e) { /* not remembered */ }
    this.tick();
    this.say(local ? `Showing your local time, ${zoneText(this.v.simTime())}` : "Showing UTC");
  }

  say(text) { this.status.textContent = text; }

  announce(why) {
    const st = this.v.timeState();
    if (why === "live") this.say("Live");
    else if (why === "pause") this.say(`Paused, ${offsetText(st.offsetMs)}`);
    else if (why === "play") this.say(`Playing, ${offsetText(st.offsetMs)}`);
    else if (why === "rate") this.say(st.rate === 1 ? "Real speed" : `${st.rate.toLocaleString()} times real speed`);
    else if (why === "end") this.say("Paused at the end of the range, one day ahead of now");
    // "seek": the slider reads out its own value
  }

  // Draw the state, then come back just after the next second of the time shown (ten times a second at most)
  tick() {
    clearTimeout(this.timer);
    if (this.v.destroyed) return;
    let st = this.v.timeState();
    if (st.live && Math.abs(st.offsetMs) > LIVE_DRIFT_MS) { this.v.setClock(this.v.wallNow()); st = this.v.timeState(); }
    this.render(st);
    const delay = st.playing ? Math.max(100, (1000 - (((st.ms % 1000) + 1000) % 1000)) / st.rate + 15) : 500;
    this.timer = setTimeout(() => this.tick(), delay);
  }

  render(st) {
    const state = st.live ? "live" : (st.playing ? "shifted" : "paused");
    this.bar.dataset.state = state;
    this.badgeText.textContent = { live: "LIVE", shifted: "NOT LIVE", paused: "PAUSED" }[state];
    this.clock.textContent = clockText(st.ms, this.local);
    this.clock.dateTime = new Date(st.ms).toISOString().slice(0, 19) + "Z";
    const zone = this.local ? zoneText(st.ms) : "UTC";
    if (this.zoneLabel.textContent !== zone) this.zoneLabel.textContent = zone;
    this.S.timebar.text = `${this.badgeText.textContent} · ${this.clock.textContent} ${zone}`;
    if (this.mode === "clock") return;
    this.zoneLabel.setAttribute("aria-label", this.local ? `Showing your local time, ${zone}. Switch to UTC`
                                                         : "Showing UTC. Switch to your local time");
    const away = offsetText(st.offsetMs) + (st.playing && st.rate !== 1 ? ` · ${st.rate}×` : "");
    this.offset.hidden = st.live;
    if (!st.live && this.offset.textContent !== away) this.offset.textContent = away;
    const play = st.playing ? "Pause" : "Play";
    if (this.playBtn.textContent !== play) this.playBtn.textContent = play;
    for (const [r, b] of this.rateBtns) b.setAttribute("aria-pressed", String(r === st.rate));
    this.nowBtn.hidden = st.live;
    if (this.slider) {
      const minutes = this.rangeMs / 60000;
      const m = Math.max(-minutes, Math.min(minutes, Math.round(st.offsetMs / 60000)));
      if (!this.dragging && Number(this.slider.value) !== m) this.slider.value = String(m);
      this.slider.setAttribute("aria-valuetext", st.live ? "Now (live)" : offsetText(st.offsetMs));
    }
  }

  destroy() {
    clearTimeout(this.timer);
    window.removeEventListener("sattrack-time", this.onTime);
    this.sizes.disconnect();
    document.body.classList.remove("st-has-timebar");
    for (const name of ["--st-credits-h", "--st-timebar-h"]) document.body.style.removeProperty(name);
  }
}

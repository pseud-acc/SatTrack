// SatTrack viewer: selecting one object (roadmap 3.4; decisions D-018, D-019, D-023, D-024, D-054).
//
// Loaded by static/viewer/viewer.js once the globe has positions. A click or tap on a dot (or a search pick, or a
// shared link) selects it: the dot gets a ring and a name label that always shows, and a panel opens with
// - a headline anyone can read: name, type and status (operating vs transmitting, with dates), who owns, operates
//   and built it, live height and speed, the longitude it sits over for a GEO object, the launch, and the
//   constellation or system it belongs to ("one of 6,617 Starlink, 6,601 active");
// - a one-line description under the name ("Active satellite · Communications · SpaceX"), from Space-Track's type,
//   SatTrack's status and GCAT's first mission category, used as GCAT writes it (owner's C2, 28 Nov 2026);
// - identity, organisations, launch, orbit, physical and status sections, each opening on its own (the browser
//   remembers which ones a visitor keeps open; C2), each with the source and as-of date of its facts, and uncertain values marked where they show (an estimated mass, an approximate date,
//   an uncertain catalogue match);
// - toggles for the orbit (one period, the past half faded), the ground track (half a period back, one ahead) and a
//   camera that follows it (D-019); "Link" copies a link that opens the globe with it selected (D-024's hash,
//   version and satellite only), "Cite" copies a one-line citation, "Page" opens the object's own page
//   (/satellite/<SATCAT number>, D-062), "Passes over me" opens the Passes page with it chosen (/passes?sat=<SATCAT
//   number>, roadmap 7.1, D-081: the link carries the satellite, never a place).
// The panel is a card at the bottom on phones and a side panel on wider screens. Exact values only: masses in kg,
// no comparisons (owner, 28 Nov 2026). The details come from the object_detail dataset, which the worker fetches on
// the first selection (D-054); until then, or if it can't be had, the panel shows the objects dataset's fields.
// When zoomed in, the ~20 objects nearest the camera get name labels too (D-023).
// Time (D-065): everything here reads the viewer's clock, which the time bar can pause, speed up or move. The orbit
// line is drawn in the Earth-fixed frame of one moment and turned with the Earth on every frame, and both lines are
// redrawn whenever the object has moved a few degrees along its orbit, so they stay right at any play speed; the
// live values refresh four times a second while playing fast; the element set's age is its age at the time shown;
// Follow is released above 100x, where the camera would circle the Earth in seconds.
// Every data string goes in with textContent.

const TYPE_LABEL = { "PAYLOAD": "Payload", "ROCKET BODY": "Rocket body", "DEBRIS": "Debris", "UNKNOWN": "Unknown type" };
const UNNAMED = "TBA - TO BE ASSIGNED";   // Space-Track's "not yet named"
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const STATUS_SOURCE = {
  gcat_psatcat: "GCAT payload catalogue",
  gcat_currentcat: "GCAT current catalogue",
  default_inactive: "no GCAT status record, so Inactive",
  space_track_object_type: "rocket bodies and debris are always Inactive (Space-Track type)",
};
// orbit_class holds the filter buttons' code (D-067); the panel names it in full (app/helper/helper__app_data.py
// ORBIT_NAMES; a test holds the two to the same values). "Over" is for geostationary objects.
export const ORBIT_NAMES = { LEO: "Low Earth orbit", MEO: "Medium Earth orbit", GSO: "Geosynchronous orbit",
                             GEO: "Geostationary orbit", VHEO: "Very high Earth orbit" };
export const GEOSTATIONARY = "GEO";
const NEAR_LABELS = 20;                  // D-023
const SECTIONS_KEY = "sattrack-open-sections";
const NEAR_LABEL_HEIGHT_M = 6.0e6;       // camera height below which nearby objects get labels
const HASH_MAX = 64;
export const FOLLOW_MAX_RATE = 100;      // Follow works up to this play speed (D-065)
const REDRAW_PER_ORBIT = 90;             // the lines are redrawn when the object has moved 1/90 of its orbit (4 degrees)
// The tracker's own address: a shared link must open the page that reads the hash. (Until 29 Nov 2026 this was the
// site root, so copied links opened the home page with nothing selected; assets/06_share_link.js forwards those.)
const SHARE_HOST = "https://www.sattrackapp.com/sat_visualisation";

const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls;
  if (text !== undefined && text !== null) e.textContent = text; return e; };
// Card A (13 Dec 2026): the card toolbar's line icons, 24 x 24, drawn in the text colour
const ICON_PATHS = {
  follow: '<circle cx="12" cy="12" r="7"/><circle cx="12" cy="12" r="2"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3"/>',
  orbit: '<ellipse cx="12" cy="12" rx="10" ry="4.5" transform="rotate(-20 12 12)"/><circle cx="12" cy="12" r="3"/>',
  ground: '<path d="M2 15c3-6 5-6 8 0s5 6 8 0 3-3 4-3"/><path d="M2 20h20" opacity=".5"/>',
  solo: '<circle cx="12" cy="12" r="3"/><circle cx="5" cy="6" r="1" opacity=".35"/><circle cx="19" cy="7" r="1" opacity=".35"/><circle cx="6" cy="18" r="1" opacity=".35"/><circle cx="18" cy="18" r="1" opacity=".35"/>',
  link: '<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/>',
  cite: '<path d="M5 18c2-1 3-3 3-6H5V6h5v6c0 4-2 6-5 7zM14 18c2-1 3-3 3-6h-3V6h5v6c0 4-2 6-5 7z"/>',
  page: '<path d="M6 2h8l4 4v16H6z"/><path d="M14 2v4h4M9 12h6M9 16h6"/>',
  passes: '<path d="M3 18a9 9 0 0 1 18 0"/><circle cx="12" cy="18" r="1.5"/><circle cx="17" cy="11" r="1.6"/>',
  more: '<circle cx="5" cy="12" r="1.3"/><circle cx="12" cy="12" r="1.3"/><circle cx="19" cy="12" r="1.3"/>',
  down: '<path d="M6 9l6 6 6-6"/>',
};
const icon = (key) => {
  const s = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  s.setAttribute("class", "sattrack-select-ico"); s.setAttribute("viewBox", "0 0 24 24"); s.setAttribute("aria-hidden", "true");
  s.innerHTML = ICON_PATHS[key];   // fixed strings above, never data
  return s;
};
const num = (v, digits = 0) => Number(v).toLocaleString("en-GB", { maximumFractionDigits: digits,
                                                                   minimumFractionDigits: digits });

export function displayName(r) {
  if (!r) return "";
  if (r.object_name === UNNAMED) return `Not yet named${r.object_id ? ` (${r.object_id})` : ""}`;
  return r.object_name || "(no name)";
}

// A GCAT vague date at the precision GCAT gives (batch 8 #24): never more digits than the source has. A trailing
// "?" (an uncertain date) reads "about ...". "current" has no date.
export function vagueDate(iso, precision) {
  if (!iso || !precision || precision.startsWith("current") || precision.startsWith("unknown")) return null;
  const unsure = precision.endsWith("?"), p = precision.replace("?", "");
  const y = Number(iso.slice(0, 4)), m = Number(iso.slice(5, 7)), d = Number(iso.slice(8, 10));
  let text;
  if (p === "millennium") text = `${Math.floor(y / 1000) * 1000}s`;
  else if (p === "century") text = `${Math.floor(y / 100) * 100}s`;
  else if (p === "decade") text = `${Math.floor(y / 10) * 10}s`;
  else if (p === "year") text = String(y);
  else if (p === "quarter") text = `Q${Math.floor((m - 1) / 3) + 1} ${y}`;
  else if (p === "month") text = `${MONTHS[m - 1]} ${y}`;
  else if (p === "day" || p === "centiday") text = `${d} ${MONTHS[m - 1]} ${y}`;
  else text = `${d} ${MONTHS[m - 1]} ${y}, ${iso.slice(11, 16)} UTC`;   // hour, minute, second
  return unsure ? `about ${text}` : text;
}

const dayText = (iso) => (iso ? vagueDate(iso, "day") : null);

// D-024's hash: format version and satellite only in 3.4 (3.5 adds time, mode, colour and types). Each field is
// checked against its allowlist; anything else is ignored.
export function parseHash(hash) {
  const text = String(hash || "").replace(/^#/, "");
  if (!text || text.length > HASH_MAX) return null;
  const params = new URLSearchParams(text);
  if (params.get("v") !== "1") return null;
  const sat = params.get("sat");
  if (!sat || !/^[1-9][0-9]{0,8}$/.test(sat)) return null;
  return { satcatId: Number(sat) };
}
export const hashFor = (satcatId) => `#v=1&sat=${satcatId}`;
// The object's own page (app/core/satellite_page.py, D-062)
export const pageFor = (satcatId) => `/satellite/${Number(satcatId)}`;
export const passesFor = (satcatId) => `/passes?sat=${Number(satcatId)}`;

// The status line: Space-Track's type and SatTrack's status, then GCAT's operating and transmitting detail.
// The type and status are in the description (describe); this line is GCAT's operating / transmitting detail.
export function statusLine(rec, det) {
  const parts = [];
  if (det) {
    const op = det.flag_still_operating, tx = det.flag_still_transmitting;
    const opEnd = vagueDate(det.end_operation_date, det.end_operation_date_precision);
    const txEnd = vagueDate(det.end_transmission_date, det.end_transmission_date_precision);
    if (op === 1) parts.push("still operating");
    else if (op === 0) parts.push(opEnd ? `stopped operating ${opEnd}` : "no longer operating");
    if (op !== 1 && tx === 1) parts.push("still transmitting");
    else if (op !== 1 && tx === 0 && txEnd && txEnd !== opEnd) parts.push(`stopped transmitting ${txEnd}`);
    // GCAT's "Z": "Zombie satellite: no longer controlled, but continues emitting a beacon signal"
    if (det.end_of_life_code === "Z") parts.push("no longer controlled, still sends a beacon");
  }
  const text = parts.join(" · ");
  return text ? text[0].toUpperCase() + text.slice(1) : "";
}

// The one-line description (owner's C2, 28 Nov 2026): status and kind, GCAT's first mission category as written,
// and who runs it; for rocket bodies and debris, the launch year. Built only from the data, no hand-made phrases.
// The operator as one name per organisation (D-061): the pipeline's operator_group_name ("SpaceX" for GCAT's
// "SpaceX/Seattle"), or operator_name in data published before that field. The Owner lines keep GCAT's own names.
export function operatorOf(det) {
  return (det && (det.operator_group_name || det.operator_name)) || null;
}

// Who runs it today (owner, 24 Dec 2026: the details card shows today's operator): the details file's operator group
// today, else the objects file's (which the worker fills with the operator at launch in files before it), else the
// operator at launch. launchedBy: the operator at launch, only when it is not today's (sold or handed on).
export function operatorToday(rec, det) {
  return (det && det.current_operator_group_name) || (rec && rec.current_operator_group_name) || operatorOf(det);
}

export function launchedBy(rec, det) {
  const today = operatorToday(rec, det), atLaunch = operatorOf(det);
  return today && atLaunch && atLaunch !== today ? atLaunch : null;
}

export function describe(rec, det) {
  const who = operatorToday(rec, det) || (det && (det.owner_org_names || [])[0]) || rec.owner_country || null;
  if (rec.object_type === "PAYLOAD") {
    const noun = rec.flag_space_station === 1 ? "space station" : "satellite";
    const status = rec.operational_status || "";
    const first = status ? `${status} ${noun}` : noun[0].toUpperCase() + noun.slice(1);
    return [first, (rec.mission_category_labels || [])[0], who].filter(Boolean).join(" · ");
  }
  const kind = TYPE_LABEL[rec.object_type] || "Unknown object";
  return [kind, rec.launch_year ? `launched ${rec.launch_year}` : null].filter(Boolean).join(" · ");
}

const list = (names, max = 3) => {
  const xs = (names || []).filter(Boolean);
  if (!xs.length) return null;
  return xs.length > max ? `${xs.slice(0, max).join(", ")} and ${xs.length - max} more` : xs.join(", ");
};

// The one-line citation "Cite" copies: what it is, the two sources with their as-of dates, and the link.
export function citation(rec, det, generatedAt) {
  const bits = [`${displayName(rec)} (SATCAT ${rec.satcat_id}${rec.object_id && rec.object_id !== "UNKNOWN" ? `, ${rec.object_id}` : ""})`];
  bits.push(`Orbital data: USSPACECOM via Space-Track.org, elements of ${dayText(rec.epoch) || "unknown date"}`);
  if (det && det.gcat_updated_at) bits.push(`details: GCAT (J. McDowell), ${dayText(det.gcat_updated_at)}`);
  const seen = generatedAt ? `, data of ${dayText(generatedAt)}` : "";
  return `${bits.join(". ")}. Via SatTrack${seen}: ${SHARE_HOST}${hashFor(rec.satcat_id)}`;
}

// Copy text: the Clipboard API where the page is a secure context, else a hidden textarea (the phone test server
// is plain http on the local network).
async function copyText(text) {
  try {
    if (navigator.clipboard && window.isSecureContext) { await navigator.clipboard.writeText(text); return true; }
  } catch (e) { /* fall through */ }
  const area = Object.assign(document.createElement("textarea"), { value: text });
  area.setAttribute("readonly", ""); area.style.position = "fixed"; area.style.opacity = "0";
  document.body.append(area); area.select();
  let ok = false;
  try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
  area.remove();
  return ok;
}

export class Selection {
  constructor(viewer, S) {
    this.v = viewer;
    this.S = S;
    this.index = null;
    this.record = null;
    this.detail = null;
    this.live = null;
    this.toggles = { orbit: false, ground: false, follow: false };
    this.gen = 0;
    const C = viewer.Cesium, scene = viewer.widget.scene;
    this.C = C;
    this.ring = scene.primitives.add(new C.PointPrimitiveCollection()).add({
      position: C.Cartesian3.ZERO, show: false, pixelSize: 13, color: C.Color.TRANSPARENT,
      outlineColor: C.Color.fromCssColorString(this.token("--st-accent-hi", "#5fd3c4")), outlineWidth: 2,
      disableDepthTestDistance: Number.POSITIVE_INFINITY,
    });
    this.labels = scene.primitives.add(new C.LabelCollection());
    this.nameLabel = this.labels.add({ show: false, text: "", font: "600 13px 'IBM Plex Sans', sans-serif",
      fillColor: C.Color.WHITE, outlineColor: C.Color.BLACK, outlineWidth: 3, style: C.LabelStyle.FILL_AND_OUTLINE,
      pixelOffset: new C.Cartesian2(10, -10), disableDepthTestDistance: Number.POSITIVE_INFINITY });
    this.near = [];
    this.nearIdx = [];
    // The orbit (turned with the Earth, frame()) and the ground track (fixed to the Earth) are drawn separately
    this.orbitLines = scene.primitives.add(new C.PolylineCollection());
    this.groundLines = scene.primitives.add(new C.PolylineCollection());
    this.linesT0 = null;                 // the time the lines were drawn for
    this.followNote = null;
    this.buildPanel();
    this.timer = setInterval(() => this.tick(), 1000);
    window.addEventListener("hashchange", () => this.fromHash());
  }

  token(name, fallback) {
    return (getComputedStyle(document.documentElement).getPropertyValue(name) || "").trim() || fallback;
  }

  // ---- selecting -------------------------------------------------------------------------------------------------
  async select(index, { fly = false, updateHash = true } = {}) {
    if (!Number.isInteger(index) || index < 0 || index >= this.v.ids.length) return;
    const gen = ++this.gen;
    this.index = index;
    this.detail = null;
    this.live = null;
    await this.v.call({ type: "pin", index });   // propagated even when the filters hide it
    const { record } = await this.v.call({ type: "info", index });
    if (gen !== this.gen) return;
    this.record = record;
    this.v.pinned = index;
    if (updateHash) this.setHash(hashFor(record.satcat_id));
    this.nameLabel.text = displayName(record);
    this.render();
    this.open(true);
    await this.v.resyncIfHidden(index);
    this.place();
    if (fly) this.flyTo();
    this.tick();
    this.publish();
    const group = record.satellite_constellation_name
      ? ["satellite_constellation_name", record.satellite_constellation_name]
      : record.primary_satellite_system_name ? ["primary_satellite_system_name", record.primary_satellite_system_name] : null;
    const [det, grp] = await Promise.all([
      this.v.call({ type: "detail", satcatId: record.satcat_id }),
      group ? this.v.call({ type: "group", field: group[0], value: group[1] }) : Promise.resolve(null),
    ]);
    if (gen !== this.gen) return;
    this.detail = det.record;
    this.detailAvailable = det.available;
    this.group = grp && group ? { name: group[1], kind: group[0], ...grp } : null;
    this.render();
    this.publish();
  }

  selectSatcat(satcatId, opts) {
    const i = Array.prototype.indexOf.call(this.v.ids, Number(satcatId));
    if (i < 0) return false;
    this.select(i, opts);
    return true;
  }

  clear({ updateHash = true } = {}) {
    this.gen++;
    this.index = null; this.record = null; this.detail = null; this.live = null; this.group = null;
    this.v.pinned = null;
    this.v.call({ type: "pin", index: null }).catch(() => {});
    if (this.toggles.follow) this.setFollow(false);
    this.toggles = { orbit: false, ground: false, follow: false };
    if (this.v.solo) { this.v.solo = false; this.v.apply(this.v.simTime()); }   // "Only this" ends with the selection
    for (const key of ["follow", "orbit", "ground", "solo"]) this.mark(key, false);
    this.clearLines();
    this.ring.show = false; this.nameLabel.show = false;
    if (updateHash) this.setHash("");
    this.open(false);
    this.publish();
    this.v.widget.scene.requestRender();
  }

  setHash(hash) {
    const url = `${location.pathname}${location.search}${hash}`;
    try { history.replaceState(history.state, "", url); } catch (e) { /* sandboxed pages */ }
  }

  fromHash() {
    const h = parseHash(location.hash);
    if (!h) return false;
    if (this.record && this.record.satcat_id === h.satcatId) return true;
    return this.selectSatcat(h.satcatId, { fly: true, updateHash: false });
  }

  flyTo() {
    const C = this.C, h = this.v.handles[this.index];
    if (!h) return;
    const p = h.position, r = C.Cartesian3.magnitude(p);
    if (!(r > 0)) return;
    const height = r - 6.371e6;
    const out = Math.max(2.5e6, height * 0.8);
    this.v.widget.scene.camera.flyTo({ destination: C.Cartesian3.multiplyByScalar(p, (r + out) / r, new C.Cartesian3()),
                                       duration: 1.5 });
  }

  // ---- every frame: the ring, the label and the follow camera sit on the selected dot; the lines keep up with time ---
  frame(t) {
    // nearby labels follow their dots (Cesium copies positions, so they're set again each frame)
    for (let k = 0; k < this.near.length; k++) this.near[k].position = this.v.handles[this.nearIdx[k]].position;
    if (this.index === null) return;
    this.place();
    if (this.linesT0 !== null) {
      if (this.orbitLines.length) this.v.earthTurn(t - this.linesT0, this.orbitLines.modelMatrix);
      if (!this.drawing && !this.S.holdLineRedraw && Math.abs(t - this.linesT0) > this.redrawMs()) this.drawLines(t);   // (held by a test)
    }
    if (this.toggles.follow) {
      const C = this.C, cam = this.v.widget.scene.camera, h = this.v.handles[this.index];
      if (h && h.show && this.S.sceneMode === "2d") this.centreFlat(h.position);   // D-079
      else if (h && h.show) {
        const offset = C.Cartesian3.clone(cam.position);
        cam.lookAtTransform(C.Transforms.eastNorthUpToFixedFrame(h.position), offset);
      }
    }
  }

  // How far the time shown may move before the lines are drawn again: the fade from past to future sits on the dot,
  // and the ground track's window slides with it
  redrawMs() {
    const period = this.record && this.record.orbital_period ? this.record.orbital_period * 60000 : 0;
    return period > 0 ? Math.max(1000, period / REDRAW_PER_ORBIT) : 60000;
  }

  clearLines() {
    this.orbitLines.removeAll(); this.groundLines.removeAll();
    this.linesT0 = null;
    this.S.selectionLines = [];
  }

  // For the browser tests: the distance (km) from the selected dot to its orbit line as drawn now (turned with the
  // Earth); null when no orbit is drawn
  orbitGap() {
    if (this.index === null || !this.orbitLines.length) return null;
    const C = this.C, dot = this.v.handles[this.index].position, m = this.orbitLines.modelMatrix;
    let best = Infinity;
    const a = new C.Cartesian3(), b = new C.Cartesian3(), ab = new C.Cartesian3(), ap = new C.Cartesian3();
    for (let n = 0; n < this.orbitLines.length; n++) {
      const pts = this.orbitLines.get(n).positions;
      for (let k = 0; k + 1 < pts.length; k++) {
        C.Matrix4.multiplyByPoint(m, pts[k], a); C.Matrix4.multiplyByPoint(m, pts[k + 1], b);
        C.Cartesian3.subtract(b, a, ab); C.Cartesian3.subtract(dot, a, ap);
        const f = Math.min(1, Math.max(0, C.Cartesian3.dot(ap, ab) / (C.Cartesian3.dot(ab, ab) || 1)));
        C.Cartesian3.add(a, C.Cartesian3.multiplyByScalar(ab, f, ab), a);
        best = Math.min(best, C.Cartesian3.distance(a, dot));
      }
    }
    return best / 1000;
  }

  // For the browser tests: the ground track's points as drawn (km, Earth-fixed), [x, y, z, x, y, z, ...]
  groundPoints() {
    const out = [];
    for (let n = 0; n < this.groundLines.length; n++) {
      for (const p of this.groundLines.get(n).positions) out.push(p.x / 1000, p.y / 1000, p.z / 1000);
    }
    return out;
  }

  place() {
    const h =this.index === null ? null : this.v.handles[this.index];
    const shown = !!(h && h.show);
    this.ring.show = shown; this.nameLabel.show = shown && !this.flat;   // the flat map writes the name in HTML (D-079)
    if (shown) { this.ring.position = h.position; this.nameLabel.position = h.position; }
  }

  // While time plays faster than 1x the live values are refreshed more often than once a wall second (D-065)
  setTickMs(ms) {
    if (ms === (this.tickMs || 1000)) return;
    this.tickMs = ms;
    clearInterval(this.timer);
    this.timer = setInterval(() => this.tick(), ms);
  }

  // Follow at high play speeds (D-065): above FOLLOW_MAX_RATE the camera would circle the Earth every few seconds,
  // so Follow is switched off and its button disabled until the speed comes down; the status box says why.
  speedChanged(rate) {
    const tooFast = rate > FOLLOW_MAX_RATE, b = this.buttons && this.buttons.follow;
    if (tooFast && this.toggles.follow) {
      this.setFollow(false);
      if (b) b.setAttribute("aria-pressed", "false");
      this.followNote = `Follow is off above ${FOLLOW_MAX_RATE}×.`;
      this.S.followReleased = (this.S.followReleased || 0) + 1;
      this.publish();
    }
    if (!tooFast) this.followNote = null;
    if (b) {
      b.disabled = tooFast;
      b.title = tooFast ? `Follow works up to ${FOLLOW_MAX_RATE}× speed` : "";
    }
    this.v.showHints();
  }

  // ---- every second: live values, the orbit and ground track, nearby labels -----------------------------------------
  async tick() {
    this.nearbyLabels();
    if (this.index === null) return;
    const gen = this.gen, i = this.index, t = this.v.simTime();
    const live = await this.v.call({ type: "state", index: i, ms: t });
    if (gen !== this.gen) return;
    this.live = live;
    this.renderLive();
    // the lines are kept up to date by frame(); here only if they are wanted and not there yet
    if ((this.toggles.orbit || this.toggles.ground) && this.linesT0 === null && !this.drawing) await this.drawLines(t);
    this.publish();
  }

  // One drawing at a time: a request that arrives meanwhile (a second toggle, a jump in time) is drawn straight after,
  // for the time shown then
  async drawLines(t) {
    const C = this.C, gen = this.gen, i = this.index;
    if (this.drawing) { this.drawAgain = true; return; }
    this.drawing = true;
    try {
      const want = [];
      if (this.toggles.orbit) want.push(this.v.call({ type: "track", index: i, ms: t, kind: "orbit" }).then((r) => ["orbit", r.positions]));
      if (this.toggles.ground) want.push(this.v.call({ type: "track", index: i, ms: t, kind: "ground" }).then((r) => ["ground", r.positions]));
      const got = await Promise.all(want);
      if (gen !== this.gen) return;
      this.orbitLines.removeAll(); this.groundLines.removeAll();
      const accent = C.Color.fromCssColorString(this.token("--st-accent-hi", "#5fd3c4"));
      for (const [kind, pos] of got) {
        if ((kind === "orbit" && !this.toggles.orbit) || (kind === "ground" && !this.toggles.ground)) continue;   // switched off meanwhile
        const pts = [];
        if (kind === "orbit") for (let k = 0; k + 2 < pos.length; k += 3) pts.push(new C.Cartesian3(pos[k] * 1000, pos[k + 1] * 1000, pos[k + 2] * 1000));
        else for (let k = 0; k + 1 < pos.length; k += 2) pts.push(C.Cartesian3.fromDegrees(pos[k], pos[k + 1], 10000));
        if (pts.length < 2) continue;
        // the past faded: orbit points span one period centred on now, ground points half a period back, one ahead
        const split = kind === "orbit" ? Math.floor(pts.length / 2) : Math.floor(pts.length / 3);
        const width = kind === "orbit" ? 1.5 : 2;
        const lines = kind === "orbit" ? this.orbitLines : this.groundLines;
        lines.add({ positions: pts.slice(0, split + 1), width, material: C.Material.fromType("Color", { color: accent.withAlpha(0.3) }) });
        lines.add({ positions: pts.slice(split), width, material: C.Material.fromType("Color", { color: accent.withAlpha(0.9) }) });
      }
      // The orbit is in the Earth-fixed frame of t: turn it by what the Earth has turned since (frame() keeps on)
      this.linesT0 = t;
      this.v.earthTurn(this.v.simTime() - t, this.orbitLines.modelMatrix);
      this.S.selectionLines = got.map(([kind, pos]) => ({ kind, points: pos.length / (kind === "orbit" ? 3 : 2) }));
      this.S.lineDraws = (this.S.lineDraws || 0) + 1;
      this.v.widget.scene.requestRender();
    } finally {
      this.drawing = false;
      if (this.drawAgain) {
        this.drawAgain = false;
        if (this.index !== null && (this.toggles.orbit || this.toggles.ground)) this.drawLines(this.v.simTime());
      }
    }
  }

  // D-023: when zoomed in, name labels on the ~20 shown objects nearest the camera.
  async nearbyLabels() {
    const C = this.C, scene = this.v.widget.scene, cam = scene.camera;
    const height = scene.globe.ellipsoid.cartesianToCartographic(cam.positionWC);
    // Not on the flat map (D-079): its camera has no height or distance to measure "near" with, and Cesium would cut
    // these labels off at the 180-degree seam
    const close = !this.flat && height && height.height < NEAR_LABEL_HEIGHT_M;
    if (!close) {
      if (this.near.length) { this.near.forEach((l) => this.labels.remove(l)); this.near = []; this.nearIdx = []; scene.requestRender(); }
      this.S.nearLabels = [];
      return;
    }
    const { handles, mask } = this.v, cp = cam.positionWC, best = [];
    for (let i = 0; i < handles.length; i++) {
      if (i === this.index || !(mask[i] || i === this.v.pinned) || !handles[i].show) continue;
      const d = C.Cartesian3.distanceSquared(cp, handles[i].position);
      if (best.length < NEAR_LABELS * 3 || d < best[best.length - 1][0]) {
        best.push([d, i]); best.sort((a, b) => a[0] - b[0]); if (best.length > NEAR_LABELS * 3) best.pop();
      }
    }
    const inView = best.filter(([, i]) => {
      const w = C.SceneTransforms.worldToWindowCoordinates(scene, handles[i].position);
      return w && w.x >= 0 && w.y >= 0 && w.x <= scene.canvas.clientWidth && w.y <= scene.canvas.clientHeight;
    }).slice(0, NEAR_LABELS).map(([, i]) => i);
    const { names } = await this.v.call({ type: "names", indices: inView });
    this.near.forEach((l) => this.labels.remove(l));
    this.nearIdx = inView;
    this.near = inView.map((i, k) => this.labels.add({ position: handles[i].position, text: names[k],
      font: "12px 'IBM Plex Sans', sans-serif", fillColor: C.Color.fromCssColorString(this.token("--st-muted", "#aab4c4")),
      outlineColor: C.Color.BLACK, outlineWidth: 2, style: C.LabelStyle.FILL_AND_OUTLINE,
      pixelOffset: new C.Cartesian2(7, -7) }));
    this.S.nearLabels = names;
    scene.requestRender();
  }

  // Follow on the flat map (D-079). The map slides so the object stays in the middle; the zoom is the
  // visitor's (the 3D follow camera would lock it), so only the centre moves and the width shown is kept.
  centreFlat(position) {
    const C = this.C, scene = this.v.widget.scene, cam = scene.camera, f = cam.frustum;
    const carto = C.Cartographic.fromCartesian(position, undefined, this.flatCarto || (this.flatCarto = new C.Cartographic()));
    if (!carto) return;
    const xy = scene.mapProjection.project(carto, this.flatXY || (this.flatXY = new C.Cartesian3()));
    cam.position.x = xy.x; cam.position.y = xy.y;
  }

  // D-079: the flat map shows one line, the ground track (where the object passes over the map). The orbit's
  // ellipse belongs to the globe: flattened, it is a second wave beside the ground track that follows no real path.
  // D-079: Cesium draws the flat map as two halves that meet at 180 degrees and cuts a label off at that line
  // (the name vanished east of Australia: owner, 6 Dec 2026). On the flat map the name is an HTML element instead,
  // placed on the dot after every frame.
  placeFlatName() {
    const e = this.flatName, h = this.index === null ? null : this.v.handles[this.index];
    const w = this.flat && h && h.show ? this.C.SceneTransforms.worldToWindowCoordinates(this.v.widget.scene, h.position) : null;
    if (!w) { if (!e.hidden) e.hidden = true; this.S.flatName = null; return; }
    const text = this.nameLabel.text;
    if (e.textContent !== text) e.textContent = text;
    e.style.transform = `translate(${Math.round(w.x + 10)}px, ${Math.round(w.y - 24)}px)`;
    if (e.hidden) e.hidden = false;
    this.S.flatName = { text, x: w.x, y: w.y };
  }

  modeChanged(mode) {
    const flat = this.flat = mode === "2d";
    if (!this.flatName) {
      const e = this.flatName = document.createElement("div");
      e.className = "sattrack-viewer-flatname"; e.hidden = true;
      this.v.container.firstElementChild.after(e);
      this.v.widget.scene.postRender.addEventListener(() => this.placeFlatName());
    }
    this.place();
    if (this.buttons && this.buttons.orbit) this.buttons.orbit.hidden = flat;
    if (flat && this.toggles.orbit) {
      this.toggles.orbit = false; this.toggles.ground = true;
      this.buttons.orbit.setAttribute("aria-pressed", "false"); this.buttons.ground.setAttribute("aria-pressed", "true");
    }
    if (this.index !== null && (this.toggles.orbit || this.toggles.ground)) { this.clearLines(); this.drawLines(this.v.simTime()); }
  }

  setFollow(on) {
    const C = this.C, cam = this.v.widget.scene.camera;
    this.toggles.follow = on;
    if (this.S.sceneMode === "2d") {
      cam.lookAtTransform(C.Matrix4.IDENTITY);
      const h = this.v.handles[this.index];
      if (on && h && h.show) this.centreFlat(h.position);
    } else if (!on) cam.lookAtTransform(C.Matrix4.IDENTITY);
    else {
      const h = this.v.handles[this.index];
      if (h && h.show) {
        const r = C.Cartesian3.magnitude(h.position), range = Math.max(1.5e6, (r - 6.371e6) * 1.2);
        cam.lookAt(h.position, new C.HeadingPitchRange(0, -Math.PI / 4, range));
      }
    }
    this.v.widget.scene.requestRender();
  }

  // ---- the panel -----------------------------------------------------------------------------------------------------
  buildPanel() {
    const p = this.panel = el("aside", "sattrack-select");
    p.id = "sattrack-select";
    p.hidden = true;
    p.setAttribute("aria-label", "Selected object");
    const head = el("div", "sattrack-select-head");
    this.nameEl = el("h2", "sattrack-select-name");
    // "–" puts the panel away as a pill and keeps the selection; "Clear" ends it (owner's option 2, 28 Nov 2026:
    // an unlabelled x read as "close the card" but dropped the satellite)
    const minimise = el("button", "sattrack-select-minimise st-icon-btn st-icon-btn-minimise");
    minimise.type = "button"; minimise.id = "sattrack-select-minimise";
    minimise.setAttribute("aria-label", "Minimise"); minimise.title = "Minimise (keeps the satellite selected)";
    minimise.addEventListener("click", (e) => { e.stopPropagation(); this.minimise(true); });
    // "–" and "×" side by side, as on a window (owner, 28 Nov 2026): minimise keeps it, × clears it
    const close = el("button", "sattrack-select-close st-icon-btn st-icon-btn-close");
    close.type = "button"; close.id = "sattrack-select-close";
    close.setAttribute("aria-label", "Clear the selection"); close.title = "Clear the selection";
    close.addEventListener("click", (e) => { e.stopPropagation(); this.clear(); });
    head.append(this.nameEl, minimise, close);
    // The card's height, for the colour key: on phones the key sits just above the card (viewer.css, --st-card-h)
    if (window.ResizeObserver) {
      new ResizeObserver(() => this.v.container.style.setProperty("--st-card-h", `${p.hidden ? 0 : p.offsetHeight}px`)).observe(p);
    }
    // The record card (look refresh; card A, 13 Dec 2026): identifiers under the name, one status line (a status dot
    // and the description, then "Still operating"), four label / value rows, the sections, then one line saying where
    // the numbers come from and how old the orbit data is; the actions are the card's footer
    this.idsEl = el("div", "sattrack-select-ids");
    this.srcEl = el("div", "sattrack-select-src");
    this.descEl = el("div", "sattrack-select-desc");
    // The pill: the selection's name while the panel is minimised; a tap brings the panel back
    const pill = this.pillEl = el("button", "sattrack-select-pill");
    pill.type = "button"; pill.id = "sattrack-select-pill"; pill.hidden = true;
    pill.addEventListener("click", () => this.minimise(false));
    this.pillNameEl = el("span", "sattrack-select-pill-name");
    pill.append(this.pillNameEl, el("span", "sattrack-select-pill-open", " ▴"));
    // On phones the card opens small ("peek": name, status, height and speed) so the globe stays visible;
    // "Details" expands it (owner, 28 Nov 2026: the full card covered over half the globe)
    this.peekEl = el("div", "sattrack-select-peek");
    this.peekLiveEl = el("span", "sattrack-select-peek-live");
    // "More ▴": a text link, plus a handle bar and the whole small card as tap targets (owner's option 3, 28 Nov 2026)
    const expand = this.expandEl = el("button", "sattrack-select-expand", "More ▴");
    expand.type = "button"; expand.id = "sattrack-select-expand"; expand.setAttribute("aria-expanded", "false");
    expand.addEventListener("click", (e) => { e.stopPropagation(); this.setExpanded(!this.panel.classList.contains("is-expanded")); });
    this.peekEl.append(this.peekLiveEl, expand);
    this.handleEl = el("div", "sattrack-select-handle");
    this.handleEl.setAttribute("aria-hidden", "true");
    // The handle steps down: expanded -> small card -> pill
    this.handleEl.addEventListener("click", (e) => {
      e.stopPropagation();
      if (this.dragged) { this.dragged = false; return; }
      if (this.panel.classList.contains("is-expanded")) this.setExpanded(false); else this.minimise(true);
    });
    // Dragging the card (owner, 28 Nov 2026: the bar promises a drag): down steps expanded -> small -> pill, up
    // expands; the card follows the finger downwards while dragging. Only on the phone card, never from a button or
    // from the scrolling details.
    const DRAG_PX = 40;
    let drag = null;
    const cardMode = () => p.classList.contains("is-card") &&
      (!window.matchMedia || window.matchMedia("(max-width: 576px)").matches);
    p.addEventListener("pointerdown", (e) => {
      if (!cardMode() || e.target.closest("button, details, a")) return;
      drag = { y: e.clientY, id: e.pointerId, moved: false };
      try { p.setPointerCapture(e.pointerId); } catch (err) { /* the finger can leave the card mid-drag */ }
    });
    p.addEventListener("pointermove", (e) => {
      if (!drag || e.pointerId !== drag.id) return;
      const dy = e.clientY - drag.y;
      if (Math.abs(dy) > 8) drag.moved = true;
      p.style.transform = dy > 0 ? `translateY(${dy}px)` : "";
    });
    const endDrag = (e) => {
      if (!drag || e.pointerId !== drag.id) return;
      const dy = e.clientY - drag.y;
      p.style.transform = "";
      this.dragged = drag.moved;
      drag = null;
      if (dy > DRAG_PX) {
        if (p.classList.contains("is-expanded")) this.setExpanded(false); else this.minimise(true);
      } else if (dy < -DRAG_PX && !p.classList.contains("is-expanded")) this.setExpanded(true);
    };
    p.addEventListener("pointerup", endDrag);
    p.addEventListener("pointercancel", (e) => { if (drag && e.pointerId === drag.id) { p.style.transform = ""; drag = null; } });
    p.addEventListener("click", (e) => {
      if (this.dragged) { this.dragged = false; return; }   // the end of a drag is not a tap
      if (!p.classList.contains("is-card") || p.classList.contains("is-expanded") || e.target.closest("button")) return;
      if (window.matchMedia && !window.matchMedia("(max-width: 576px)").matches) return;   // the card is phones only
      this.setExpanded(true);
    });
    this.statusEl = el("div", "sattrack-select-status");
    this.factsEl = el("dl", "sattrack-select-facts");
    this.buttons = {};
    // Card A, as built (owner's pick, round 11, 13 Dec 2026): header, details and actions are one card. The actions are
    // the card's own footer: no box of its own, a hairline above it and a shadow while details scroll under it (and
    // one under the header once scrolled). Four equal cells: Follow, Orbit, Ground track, More; on = blue text, blue
    // icon and a short blue bar, never a tick or a change of width. Only this is a checkable item in More; while it is
    // on, a blue line above the footer says so, with Show all.
    const HINT = { follow: "Keep it in the middle of the view", orbit: "Draw its path around the Earth",
                   ground: "Draw the line under it on the ground" };
    const bar = el("div", "sattrack-select-bar");
    bar.setAttribute("role", "toolbar"); bar.setAttribute("aria-label", "Show on the globe");
    for (const [key, text] of [["follow", "Follow"], ["orbit", "Orbit"], ["ground", "Ground track"]]) {
      const b = el("button", "sattrack-select-toggle sattrack-select-cell");
      b.type = "button"; b.id = `sattrack-select-${key}`; b.setAttribute("aria-pressed", "false"); b.title = HINT[key];
      const l = el("span", "sattrack-select-cl", text); l.dataset.t = text;   // data-t: the bold width, kept
      b.append(icon(key), l);
      b.addEventListener("click", () => this.toggle(key));
      this.buttons[key] = b; bar.append(b);
    }
    const later = el("div", "sattrack-select-menu");
    later.id = "sattrack-select-later"; later.hidden = true; later.setAttribute("role", "menu");
    later.setAttribute("aria-label", "More");
    const more = this.moreEl = el("button", "sattrack-select-cell sattrack-select-more");
    more.type = "button"; more.id = "sattrack-select-more";
    more.setAttribute("aria-expanded", "false"); more.setAttribute("aria-haspopup", "menu"); more.setAttribute("aria-controls", later.id);
    more.title = "Only this, Link, Cite, Page, Passes over me";
    const ml = el("span", "sattrack-select-cl", "More"); ml.dataset.t = "More";
    more.append(icon("more"), ml);
    bar.append(more);
    // More's list opens upwards inside the card and never over its header (owner, 13 Dec 2026): it may be as tall as
    // the room between the header and the footer, and scrolls if it needs more (offsets: the card's own pixels)
    const fitMore = () => {
      const top = p.querySelector(".sattrack-select-top"), foot = p.querySelector(".sattrack-select-foot");
      if (!top || !foot) return;
      const room = foot.offsetTop - (top.offsetTop + top.offsetHeight) - 12;
      later.style.maxHeight = `${Math.max(room, 40)}px`;   // at least one row, scrolling
    };
    const setMore = this.setMore = (on) => {
      if (on) fitMore();
      later.hidden = !on; more.setAttribute("aria-expanded", String(on));
      p.classList.toggle("is-more-open", on); this.S.selectionMoreOpen = on;
    };
    more.addEventListener("click", (e) => { e.stopPropagation(); setMore(later.hidden); });
    document.addEventListener("click", (e) => { if (!later.hidden && !later.contains(e.target) && e.target !== more) setMore(false); });
    // Escape closes the open list first (before the drawer or the selection hear it), and goes back to More
    document.addEventListener("keydown", (e) => {
      if (e.key !== "Escape" || later.hidden) return;
      e.stopImmediatePropagation(); e.preventDefault(); setMore(false); more.focus();
    }, true);
    later.addEventListener("click", (e) => { if (e.target.closest("a")) setMore(false); });
    // In the More list each action is an icon, its label and a short hint
    const item = (node, key, label, hint) => {
      node.textContent = "";
      node.classList.add("sattrack-select-mi");
      node.setAttribute("role", "menuitem");
      node.append(icon(key), el("span", "sattrack-select-al", label), el("small", null, hint));
      return node;
    };
    // Only this (D-079): checkable, first in the list
    const solo = item(el("button", "sattrack-select-copy sattrack-select-solo"), "solo", "Only this", "Hide every other object");
    solo.type = "button"; solo.id = "sattrack-select-solo";
    solo.setAttribute("role", "menuitemcheckbox"); solo.setAttribute("aria-checked", "false");
    solo.addEventListener("click", () => this.toggle("solo"));
    this.buttons.solo = solo;
    const sep = el("hr"); sep.setAttribute("role", "separator");
    later.append(solo, sep);
    for (const [key, text, hint] of [["link", "Link", "Copy a link to this view"], ["cite", "Cite", "Copy a one-line citation"]]) {
      const b = item(el("button", "sattrack-select-copy"), key, text, hint);
      b.type = "button"; b.id = `sattrack-select-${key}`;
      b.addEventListener("click", () => this.copy(key, b));
      this.buttons[key] = b; later.append(b);
    }
    // "Page": the object's own page (/satellite/<SATCAT number>, roadmap 5.4, D-062), with these details at an
    // address that can be shared, cited and found by search engines. A plain link; render() sets its address.
    const pageLink = this.pageEl = item(el("a", "sattrack-select-copy sattrack-select-page"), "page", "Page", "Open its own page");
    pageLink.id = "sattrack-select-page"; pageLink.title = "Open this object's page";
    later.append(pageLink);
    // "Passes over me" (roadmap 7.1, D-081; owner, 7 Dec 2026): when this object passes over the visitor's place,
    // on the Passes page. A plain link carrying the SATCAT number only; the place is chosen there and stays there.
    const passesLink = this.passesEl = item(el("a", "sattrack-select-copy sattrack-select-page sattrack-select-passes"), "passes",
                                            "Passes over me", "When it passes over you");
    passesLink.id = "sattrack-select-passes"; passesLink.title = "When it passes over you";
    later.append(passesLink);
    // "Only this" is on: said in words, with the way back
    const strip = this.soloStripEl = el("div", "sattrack-select-solostrip");
    strip.id = "sattrack-select-solostrip"; strip.hidden = true; strip.setAttribute("role", "status");
    const showAll = el("button", "sattrack-select-showall", "Show all");
    showAll.type = "button"; showAll.id = "sattrack-select-showall";
    showAll.addEventListener("click", () => { if (this.toggles.solo) this.toggle("solo"); });
    strip.append(el("span", null, "Only this object is shown on the globe"), showAll);
    this.sectionsEl = el("div", "sattrack-select-sections");
    this.noteEl = el("div", "sattrack-select-note");
    // The drag bar, name, – and × stay in view while the details scroll (owner, 28 Nov 2026)
    const top = el("div", "sattrack-select-top");
    top.append(this.handleEl, head, this.idsEl);
    const body = this.bodyEl = el("div", "sattrack-select-body");
    body.append(this.descEl, this.statusEl, this.peekEl, this.factsEl, this.sectionsEl, this.srcEl, this.noteEl);
    const foot = el("div", "sattrack-select-foot");
    foot.append(strip, bar, later);
    p.append(top, body, foot);
    // the scroll edges: a shadow under the header once scrolled, one above the footer while details are below
    const edges = () => {
      p.classList.toggle("is-scrolled", body.scrollTop > 1);
      p.classList.toggle("is-below", body.scrollTop + body.clientHeight < body.scrollHeight - 1);
    };
    body.addEventListener("scroll", edges, { passive: true });
    // the open phone card: a swipe that starts on the name or the status lines scrolls the details too (owner, 6 Dec
    // 2026: it "wouldn't scroll up to more satellite details"); the header itself stays put (card A), the bar still drags
    let swipeY = null, swipeTop = 0;
    top.addEventListener("touchstart", (e) => {
      swipeY = p.classList.contains("is-expanded") && !e.target.closest(".sattrack-select-handle, button") ? e.touches[0].clientY : null;
      swipeTop = body.scrollTop;
    }, { passive: true });
    top.addEventListener("touchmove", (e) => { if (swipeY !== null) body.scrollTop = swipeTop + (swipeY - e.touches[0].clientY); }, { passive: true });
    top.addEventListener("touchend", () => { swipeY = null; }, { passive: true });
    if (window.ResizeObserver) { const ro = new ResizeObserver(edges); ro.observe(body); ro.observe(this.factsEl); ro.observe(this.sectionsEl); }
    this.edges = edges;
    this.v.container.append(p, pill);
  }

  mark(key, on) {
    const b = this.buttons && this.buttons[key];
    if (!b) return;
    if (key === "solo") {
      b.setAttribute("aria-checked", String(on));
      b.querySelector("small").textContent = on ? "On" : "Hide every other object";
      if (this.soloStripEl) this.soloStripEl.hidden = !on;
    } else b.setAttribute("aria-pressed", String(on));
  }

  setExpanded(on) {
    this.panel.classList.toggle("is-expanded", on);
    this.expandEl.setAttribute("aria-expanded", String(on));
    this.expandEl.textContent = on ? "Less ▾" : "More ▴";
    this.S.selectionExpanded = on;
  }

  // Minimised: the panel hides and the pill shows; the ring, label, live values and lines carry on
  minimise(on) {
    if (this.index === null) return;
    this.minimised = on;
    this.panel.hidden = on;
    this.pillEl.hidden = !on;
    this.pillNameEl.textContent = this.record ? displayName(this.record) : "";
    this.S.selectionMinimised = on;
  }

  open(on) {
    if (on && (this.panel.hidden || this.minimised)) this.setExpanded(false);   // a new selection opens small on phones
    this.minimised = false;
    this.S.selectionMinimised = false;
    this.pillEl.hidden = true;
    this.panel.hidden = !on;
    this.panel.classList.add("is-card");   // a card at the bottom on phones (owner, 28 Nov 2026, after trying it)
    this.v.container.classList.toggle("has-selection", on);
  }

  toggle(key) {
    if (this.index === null) return;
    const on = !this.toggles[key];
    if (key === "follow") this.setFollow(on);
    else if (key === "solo") {   // "Only this" (D-079): hide every other object; show the ground track so there is a path to read
      this.toggles.solo = this.v.solo = on;
      if (on && !this.toggles.orbit && !this.toggles.ground) {
        this.toggles.ground = true; this.mark("ground", true);
        this.drawLines(this.v.simTime());
      }
      this.v.apply(this.v.simTime());
      this.v.widget.scene.requestRender();
    } else {
      this.toggles[key] = on;
      if (!this.toggles.orbit && !this.toggles.ground) { this.clearLines(); this.v.widget.scene.requestRender(); }
      else this.drawLines(this.v.simTime());
    }
    this.mark(key, on);
    this.publish();
    if (on && (key === "follow" || key === "orbit") && window.sattrackDid) window.sattrackDid(`satellite_${key}`);
  }

  async copy(key, button) {
    if (!this.record) return;
    const text = key === "link" ? `${SHARE_HOST}${hashFor(this.record.satcat_id)}`
                                : citation(this.record, this.detail, this.S.generatedAt);
    const ok = await copyText(text);
    this.S.copied = { key, text, ok };
    if (ok && window.sattrackDid) window.sattrackDid(key === "link" ? "link_copied" : "data_taken");
    const label = key === "link" ? "Link" : "Cite";
    const target = button.querySelector(".sattrack-select-al") || button;   // the label only, not the hint
    target.textContent = ok ? "Copied" : "Copy failed";
    setTimeout(() => { target.textContent = label; }, 1500);
  }

  // note: shown after the value; kind "info" (where it came from) is muted, anything else is an uncertainty (warning)
  fact(dl, term, value, note, kind) {
    if (value === null || value === undefined || value === "") return;
    const dt = el("dt", null, term), dd = el("dd");
    // a value wraps only between words: a hyphenated name ("Soyuz-ST-B", "2022-012AH") is never split at its hyphen
    // (owner, 13 Dec 2026); the text itself is unchanged, so it copies as written
    for (const part of String(value).split(/(\s+)/)) {
      if (/\S-\S/.test(part)) dd.append(el("span", "sattrack-select-nb", part)); else if (part) dd.append(part);
    }
    // a note on its own line under the value (kind "below"), else after it: where it came from ("info") or a doubt
    if (note && kind === "below") dd.append(el("span", "sattrack-select-from sattrack-select-below", ` ${note}`));
    else if (note) dd.append(el("span", kind === "info" ? "sattrack-select-from" : "sattrack-select-unsure", ` ${note}`));
    dl.append(dt, dd);
    return dd;
  }

  render() {
    const r = this.record, d = this.detail;
    if (!r) return;
    this.nameEl.textContent = displayName(r);
    // the header's status line (card A): the status dot (the globe's status colour) and the one-line description
    const dot = el("i", `sattrack-select-dot${/^active/i.test(r.operational_status || "") ? " is-active" : ""}`);
    if (r.operational_status) dot.title = r.operational_status;
    this.descEl.replaceChildren(dot, el("span", null, describe(r, d)));
    this.pageEl.href = pageFor(r.satcat_id);
    this.passesEl.href = passesFor(r.satcat_id);
    this.statusEl.textContent = statusLine(r, d);
    this.idsEl.textContent = [`SATCAT ${r.satcat_id}`, r.object_id && r.object_id !== "UNKNOWN" ? r.object_id : null]
      .filter(Boolean).join(" · ");
    const f = this.factsEl;
    f.textContent = "";
    // The default card shows four rows only (owner, 13 Dec 2026, picking A: "less detail on the default card"):
    // Height with the orbit class, Owner, Launched, and the constellation or system when it has one. Every other fact
    // is in the sections below (speed, orbit data age and period under Orbit, operator and builder under
    // Organisations); the orbit data's age also shows in the source line.
    this.liveEls = { height: this.fact(f, "Height", "…") };
    this.fact(f, "Owner", d ? list(d.owner_org_names) || r.owner_country : r.owner_country);
    // Launched, short (owner, 13 Dec 2026): the day, the rocket and the site, "10 Feb 2022 · Soyuz-ST-B · Kourou"; the
    // time of day is under Launch (Date)
    const dayOnly = (prec) => prec && /^(hour|minute|second)/.test(prec) ? prec.replace(/^[a-z]+/, "day") : prec;
    const launched = d ? vagueDate(d.launch_datetime, dayOnly(d.launch_datetime_precision)) : (r.launch_year ? String(r.launch_year) : null);
    this.fact(f, "Launched", launched ? [launched, d && d.launch_vehicle_type, d && d.site_name].filter(Boolean).join(" · ") : null);
    if (this.group && this.group.total > 1) {
      // "(2 active)" stays in one piece when the value wraps: no bracket left alone on a line (owner, 13 Dec 2026)
      this.fact(f, this.group.kind === "satellite_constellation_name" ? "Constellation" : "System",
        `One of ${num(this.group.total)} ${this.group.name} `)
        .append(el("span", "sattrack-select-nb", `(${num(this.group.active)} active)`));
    } else if (r.satellite_constellation_name || r.primary_satellite_system_name) {
      this.fact(f, r.satellite_constellation_name ? "Constellation" : "System",
                r.satellite_constellation_name || r.primary_satellite_system_name);
    }
    // An amateur radio satellite says so, with the way to its frequencies (D-128)
    if (((this.v.config && this.v.config.radio) || []).includes(r.satcat_id)) {
      const link = el("a", null, "Amateur: see frequencies");
      link.href = `${pageFor(r.satcat_id)}#sat-sec-radio`;
      this.fact(f, "Radio", " ").replaceChildren(link);
    }
    this.renderSections();
    this.renderLive();
    if (this.edges) requestAnimationFrame(this.edges);
    this.noteEl.textContent = this.detailAvailable === false ? "More details aren't available right now." : "";
  }

  // Where the element set comes from and how old it is at the time shown (D-020, D-065): the further the time shown
  // is from the set's epoch, the less exact the position
  elementsText() {
    const r = this.record;
    const age = r && r.epoch ? (this.v.simTime() - Date.parse(`${r.epoch.slice(0, 19)}Z`)) / 86400000 : null;
    let aged = "";
    if (age !== null && age >= 0) aged = ` (${num(age, 1)} days old${this.v.live ? "" : " at the time shown"})`;
    else if (age !== null) aged = ` (measured ${num(-age, 1)} days after the time shown)`;
    return `Source: USSPACECOM via Space-Track.org, elements of ${dayText(r && r.epoch) || "unknown date"}${aged}` +
           ". Public element sets must not be used for conjunction assessment.";
  }

  renderLive() {
    const L = this.live, E = this.liveEls || {};
    const set = (node, text) => { if (node) node.textContent = text; };
    if (this.elementsEl && this.record) {
      const text = this.elementsText();
      if (this.elementsEl.textContent !== text) this.elementsEl.textContent = text;
    }
    if (this.record) {   // the age of the element set at the time shown, and the card's source line
      const r = this.record, d = this.detail;
      const hours = r.epoch ? (this.v.simTime() - Date.parse(`${r.epoch.slice(0, 19)}Z`)) / 3600000 : null;
      const age = hours === null ? "not available" : hours < 0 ? `measured ${num(-hours / 24, 1)} days later`
        : hours < 48 ? `${num(hours)} h` : `${num(hours / 24, 1)} days`;
      set(E.age, age);
      const src = `Orbit: USSPACECOM via Space-Track.org, elements of ${dayText(r.epoch) || "unknown date"}` +
        (hours === null ? "" : hours < 0 ? ` (${age})` : ` (${age} old)`) +
        (d && d.gcat_updated_at ? ` · Details: GCAT (J. McDowell), ${dayText(d.gcat_updated_at)}` : "") +
        ". Not for conjunction assessment.";
      if (this.srcEl.textContent !== src) this.srcEl.textContent = src;
    }
    if (!L || L.heightKm === null) {
      set(E.height, "not available"); set(E.speed, "not available"); set(E.lon, "not available");
      if (this.peekLiveEl) this.peekLiveEl.textContent = "";
      return;
    }
    // Orbit class with the height (owner, 28 Nov 2026: basic satellite info, on phones too): the code on the phone's
    // small card, the full name (D-067) in the panel
    const oc = this.record && this.record.orbit_class;
    const name = oc && ORBIT_NAMES[oc];
    if (this.peekLiveEl) {
      this.peekLiveEl.textContent = `${num(L.heightKm)} km${oc ? ` · ${oc}` : ""} · ${num(L.speedKms, 2)} km/s` +
        (oc === GEOSTATIONARY ? ` · over ${num(Math.abs(L.lon), 1)}°${L.lon >= 0 ? "E" : "W"}` : "");
      this.peekLiveEl.title = name || "";
    }
    set(E.height, `${num(L.heightKm)} km` + (oc ? ` · ${name ? `${name} (${oc})` : oc}` : ""));
    set(E.speed, `${num(L.speedKms, 2)} km/s (${num(L.speedKms * 3600)} km/h)`);
    set(E.lon, `${num(Math.abs(L.lon), 1)}°${L.lon >= 0 ? "E" : "W"}`);
  }

  // Which sections this visitor keeps open (C2): remembered in this browser only; a blocked store just forgets.
  openSections() {
    try { return new Set(JSON.parse(localStorage.getItem(SECTIONS_KEY) || "[]")); } catch (e) { return new Set(); }
  }

  rememberSection(title, open) {
    const set = this.openSections();
    if (open) set.add(title); else set.delete(title);
    try { localStorage.setItem(SECTIONS_KEY, JSON.stringify([...set])); } catch (e) { /* not remembered */ }
  }

  section(title, rows, source) {
    const rowsIn = rows.filter((x) => x && x[1] !== null && x[1] !== undefined && x[1] !== "");
    if (!rowsIn.length) return;
    const s = el("details", "sattrack-select-section");
    s.id = `sattrack-select-sec-${title.toLowerCase()}`;
    s.open = this.openSections().has(title);
    const summary = el("summary");
    summary.append(el("h3", null, title), el("small", "sattrack-select-count", String(rowsIn.length)), icon("down"));
    s.append(summary);
    s.addEventListener("toggle", () => { this.rememberSection(title, s.open); if (this.edges) this.edges(); });
    const dl = el("dl");
    for (const [term, value, note, kind, liveKey] of rowsIn) {
      const dd = this.fact(dl, term, value, note, kind);
      if (liveKey) this.liveEls[liveKey] = dd;
    }
    s.append(dl);
    if (source) s.append(el("div", "sattrack-select-source", source));
    this.sectionsEl.append(s);
  }

  renderSections() {
    const r = this.record, d = this.detail, S = this.S;
    this.sectionsEl.textContent = "";
    // the sections are a group of their own under the four key rows: a divider, then a small "More details" label
    this.sectionsEl.append(el("div", "sattrack-select-overline", "More details"));
    const gcat = d && d.gcat_updated_at ? `Source: GCAT (J. McDowell, planet4589.org), catalogue of ${dayText(d.gcat_updated_at)}` : null;
    this.elementsEl = null;
    this.section("Identity", [
      ["SATCAT number", String(r.satcat_id)],
      ["International designator", r.object_id && r.object_id !== "UNKNOWN" ? r.object_id : null],
      ["GCAT ID", d && d.jcat, d && d.flag_catalog_match_uncertain === 1 ? "(GCAT's match to this number is uncertain)" : null],
      ["Type", TYPE_LABEL[r.object_type], d && d.object_type_source === "gcat" ? "(from GCAT: Space-Track says unknown)" : null, "info"],
      ["Programme", d && d.satellite_program],
      ["Mission", (r.mission_category_labels || []).join(", ") || null,
       d && d.mission_details_source === "inherited_parent" ? "(from the payload it came from)" : null, "info"],
    ], gcat);
    if (d) {
      this.section("Organisations", [
        ["Owners", list(d.owner_org_names, 10)],
        ["Owner country", (d.owner_country_codes || []).join(", ") || r.owner_country],
        ["Operator", operatorToday(r, d), launchedBy(r, d) ? `Launched by ${launchedBy(r, d)}` : null, "below"],
        ["Manufacturers", list(d.manufacturer_org_names, 10)],
        ["Launch agency", list(d.launch_agency_org_names, 10)],
      ], gcat);
      const site = d.site_name ? `${d.site_name}${d.site_latitude !== null && d.site_longitude !== null
        ? ` (${num(Math.abs(d.site_latitude), 2)}°${d.site_latitude >= 0 ? "N" : "S"}, ${num(Math.abs(d.site_longitude), 2)}°${d.site_longitude >= 0 ? "E" : "W"})` : ""}` : null;
      this.section("Launch", [
        ["Date", vagueDate(d.launch_datetime, d.launch_datetime_precision)],
        ["Vehicle", [d.launch_vehicle_type, d.launch_vehicle_family && d.launch_vehicle_family !== d.launch_vehicle_type ? `(${d.launch_vehicle_family} family)` : null].filter(Boolean).join(" ") || null],
        ["Site", site],
        ["Flight", d.flight_id],
      ], gcat && (d.launch_details_source === "inherited_launch" ? `${gcat}; from its launch's record` : gcat));
    }
    this.section("Orbit", [
      ["Speed", "…", null, null, "speed"],
      ["Orbit data age", "…", null, null, "age"],
      ["Over", r.orbit_class === GEOSTATIONARY ? "…" : null, null, null, "lon"],
      ["Orbit class", r.orbit_class && ORBIT_NAMES[r.orbit_class] ? `${ORBIT_NAMES[r.orbit_class]} (${r.orbit_class})` : r.orbit_class],
      // Shown only when it applies (owner, 30 Nov 2026): eccentricity 0.50 or more, GCAT's MEO/HEO boundary (D-067)
      ["Shape", r.flag_highly_elliptical === 1 ? "Highly elliptical" : null],
      ["Period", r.orbital_period ? `${num(r.orbital_period, 1)} min (${num(1440 / r.orbital_period, 1)} orbits a day)` : null],
      ["Inclination", r.inclination !== null && r.inclination !== undefined ? `${num(r.inclination, 2)}°` : null],
      ["Eccentricity", r.eccentricity !== null && r.eccentricity !== undefined ? num(r.eccentricity, 5) : null],
      ["Apogee / perigee", d && d.apoapsis !== null && d.periapsis !== null ? `${num(d.apoapsis)} / ${num(d.periapsis)} km` : null],
      ["Orbit conflict", d && d.flag_orbit_conflict === 1 ? "Space-Track still tracks it, but GCAT says it came down" : null],
    ], this.elementsText());
    this.elementsEl = this.sectionsEl.querySelector("#sattrack-select-sec-orbit .sattrack-select-source");
    if (d) {
      this.section("Physical", [
        ["Launch mass", d.mass_kg !== null ? `${num(d.mass_kg)} kg` : null, d.flag_mass_estimated === 1 ? "(estimate, good to about 20%)" : null],
        ["Dry mass", d.dry_mass_kg !== null ? `${num(d.dry_mass_kg)} kg` : null],
        ["Span", d.span_m !== null ? `${num(d.span_m, 1)} m` : null],
        ["Radar size", d.rcs_size ? `${d.rcs_size[0]}${d.rcs_size.slice(1).toLowerCase()} (Space-Track)` : null],
      ], gcat);
      this.section("Status", [
        ["Status", r.operational_status, STATUS_SOURCE[d.operational_status_source] ? `(${STATUS_SOURCE[d.operational_status_source]})` : null, "info"],
        ["Operating", d.flag_still_operating === 1 ? "Yes" : d.flag_still_operating === 0
          ? `No${vagueDate(d.end_operation_date, d.end_operation_date_precision) ? `, since ${vagueDate(d.end_operation_date, d.end_operation_date_precision)}` : ""}` : null],
        ["Transmitting", d.flag_still_transmitting === 1 ? "Yes" : d.flag_still_transmitting === 0
          ? `No${vagueDate(d.end_transmission_date, d.end_transmission_date_precision) ? `, since ${vagueDate(d.end_transmission_date, d.end_transmission_date_precision)}` : ""}` : null],
      ], gcat);
    }
    if (r.satellite_constellation_name || r.primary_satellite_system_name) {
      this.section("Group", [
        ["Constellation", r.satellite_constellation_name],
        ["System", r.primary_satellite_system_name],
      ], "Source: CelesTrak groups (Dr T.S. Kelso), completed from GCAT");
    }
    S.selectionSections = Array.from(this.sectionsEl.querySelectorAll("h3"), (h) => h.textContent);
  }

  // For the browser tests
  publish() {
    const r = this.record;
    this.S.selection = r ? { satcat_id: r.satcat_id, name: displayName(r), detail: !!this.detail,
                             live: this.live, toggles: { ...this.toggles } } : null;
  }

  destroy() {
    clearInterval(this.timer);
  }
}

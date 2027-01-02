// The In orbit page's globe (D-153; app/core/in_orbit_entry.py writes the page): the front page's globe, dataset and
// worker, with every object in the colour of its kind. It turns slowly by itself, never because the page scrolls, and
// stays still for a visitor who asked for less motion. The colours are read from the key beside it, so they can't differ.
// Without this script, or without WebGL, the page reads the same and the empty box goes.
import { StoryGlobe } from "./story_globe.js";

const REFRESH_MS = 20_000, root = document.querySelector("#page-in-orbit"), config = JSON.parse(root.dataset.config);
const status = window.sattrackInOrbit = { ready: false, drawn: false, error: null, globe: null, kinds: null };
const off = (error) => { status.error = String((error && error.message) || error); root.classList.add("x-is-off"); };
const colour = (k) => getComputedStyle(root.querySelector(`[data-kind="${k}"]`)).backgroundColor.match(/[\d.]+/g).slice(0, 3).map(Number);

function begin() {
  const url = (u) => new URL(u, location.href).href;
  const globe = status.globe = new StoryGlobe(root.querySelector(".x-io-gl"), root.querySelector(".x-io-ov"), { earth: config.earth, ice: config.ice, lights: config.lights,
    font: getComputedStyle(root).fontFamily,
    frame: (W, H) => ({ x: W / 2, y: H / 2, r: Math.min(W, H) * (W < 340 ? 0.4 : 0.36), grow: 1, small: W < 300 ? 0.8 : 1 }) });
  status.kinds = ["w", "i", "r", "d"].map(colour);
  let first; const dots = new Promise((r) => { first = r; });
  Promise.all([globe.pictures, dots]).then(() => { root.classList.add("x-is-drawn"); status.drawn = true; }).catch(off);
  const worker = new Worker(config.worker, { type: "module" }), compute = () => worker.postMessage({ type: "compute", when: Date.now() });
  worker.onmessage = ({ data: m }) => {
    if (m.type === "error") { off(m.error); return; }
    if (m.type !== "ready" && m.type !== "states") return;
    globe.set(m);
    if (m.type === "ready") { status.ready = true; globe.show({ mode: 4, kinds: status.kinds, spin: true, view: { lat: 18 }, instant: true }); first(); }
  };
  worker.onerror = (e) => off(e.message || "worker");
  worker.postMessage({ type: "init", satellite: url(config.satellite), data: url(config.data), when: Date.now() });
  setInterval(() => { if (status.ready && !document.hidden) compute(); }, REFRESH_MS);
  document.addEventListener("visibilitychange", () => { if (!document.hidden && status.ready) compute(); });
}
try { begin(); } catch (e) { off(e); }

// Look refresh round 5 (owner, 12 Dec 2026: "use the users lon/lat if available"): where the opening view is centred.
// Loaded only in the design preview (static/viewer/viewer.js and static/viewer/reentry_globe.js import it there).
//
// The rule: a place this browser ALREADY has for the visitor, without asking for anything, else the time zone.
//   1. "saved":       the place kept by the Passes page ("Remember on this device": localStorage sattrack.passes.v1);
//   2. "geolocation": the browser's location, only when the Permissions API says the permission is already "granted"
//                     for this site (then reading it shows no prompt). "prompt" and "denied" are never asked;
//   3. "timezone":    the device's standard-time offset from UTC, 15 degrees of longitude an hour (round 4); no latitude.
// Nothing here can raise a permission prompt, and nothing is sent anywhere: the place only turns the camera.
const PASSES_KEY = "sattrack.passes.v1";   // static/passes/passes.js

const valid = (lat, lon) => Number.isFinite(lat) && Number.isFinite(lon) && Math.abs(lat) <= 90 && Math.abs(lon) <= 180;

export function savedPlace() {
  try {
    const doc = JSON.parse(window.localStorage.getItem(PASSES_KEY) || "null");
    const p = doc && doc.v === 1 && doc.place;
    if (!p) return null;
    const lat = Number(p.lat), lon = Number(p.lon);
    return valid(lat, lon) ? { lat, lon, source: "saved" } : null;
  } catch (e) { return null; }
}

export function timezonePlace() {
  try {
    const year = new Date().getFullYear();
    const minutes = Math.max(new Date(year, 0, 1).getTimezoneOffset(), new Date(year, 6, 1).getTimezoneOffset());
    if (!Number.isFinite(minutes)) return null;
    let lon = -minutes / 4 || 0;                  // 60 minutes = 15 degrees; east is positive
    if (lon > 180) lon -= 360; else if (lon < -180) lon += 360;
    return { lat: null, lon, source: "timezone" };
  } catch (e) { return null; }
}

// What is known at once, with no waiting: the saved place, else the time zone, else null
export function placeNow() { return savedPlace() || timezonePlace(); }

// The browser's own location, resolved only if the permission is already granted; null otherwise (never prompts).
// Coarse and cached is fine: it only turns the globe.
export async function grantedPlace(timeoutMs = 4000) {
  try {
    if (!window.isSecureContext || !navigator.geolocation || !navigator.permissions || !navigator.permissions.query) return null;
    const status = await navigator.permissions.query({ name: "geolocation" });
    if (!status || status.state !== "granted") return null;       // "prompt" or "denied": do not ask
    return await new Promise((resolve) => {
      const timer = setTimeout(() => resolve(null), timeoutMs + 500);
      navigator.geolocation.getCurrentPosition(
        (pos) => { clearTimeout(timer);
          const lat = pos.coords.latitude, lon = pos.coords.longitude;
          resolve(valid(lat, lon) ? { lat, lon, source: "geolocation" } : null); },
        () => { clearTimeout(timer); resolve(null); },
        { enableHighAccuracy: false, maximumAge: 24 * 3600 * 1000, timeout: timeoutMs });
    });
  } catch (e) { return null; }
}

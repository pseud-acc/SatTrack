// SatTrack Look now: magnetic declination from NOAA's World Magnetic Model (roadmap 7.1, D-083). A phone's compass
// points to magnetic north; adding the declination at the visitor's place gives true north, which the satellite's
// bearing is measured from.
//
// The model is the publisher's coefficient file (WMM.COF, public domain), pinned, verified and published by the
// pipeline as the wmm dataset (/data/wmm.json, D-082 amended). This file is the standard evaluation of it, written here (no library): the
// geomagnetic potential's spherical-harmonic series to degree 12, with Schmidt semi-normalised associated Legendre
// functions, as "The US/UK World Magnetic Model for 2025-2030" (NOAA NCEI, section 1.2 and equations 5 to 18)
// sets out. tests/e2e/test_look_now.py checks it against the test values NOAA publishes with the coefficients.
//
// declination(model, latitude, longitude, heightKm, decimalYear) -> degrees, east of true north positive.

const RAD = Math.PI / 180;
const A = 6378.137, F = 1 / 298.257223563;   // WGS 84
const REF = 6371.2;                          // the model's reference radius, km

// The pipeline's wmm dataset (D-082, amended: one record per coefficient, the model's header in `model`) as the
// model the functions below take, or null if it isn't one.
export function modelFrom(doc) {
  const m = doc && doc.model, rows = doc && doc.records;
  if (!m || !Array.isArray(rows) || !rows.length) return null;
  return { model: m.name, epoch: m.epoch, degree: m.degree,
           coefficients: rows.map((r) => [r.n, r.m, r.g, r.h, r.g_change, r.h_change]) };
}

export function decimalYear(ms) {
  const d = new Date(ms), y = d.getUTCFullYear();
  const start = Date.UTC(y, 0, 1), end = Date.UTC(y + 1, 0, 1);
  return y + (ms - start) / (end - start);
}

// The field's north (X), east (Y) and down (Z) components in nT, in the geodetic frame at the place
export function field(model, latitude, longitude, heightKm, year) {
  const N = model.degree, dt = year - model.epoch;
  const g = [], hh = [];
  for (let n = 0; n <= N; n++) { g.push(new Float64Array(n + 1)); hh.push(new Float64Array(n + 1)); }
  for (const [n, m, gnm, hnm, gdot, hdot] of model.coefficients) { g[n][m] = gnm + dt * gdot; hh[n][m] = hnm + dt * hdot; }

  // geodetic to geocentric (spherical) coordinates
  const phi = latitude * RAD, lam = longitude * RAD, e2 = F * (2 - F);
  const rc = A / Math.sqrt(1 - e2 * Math.sin(phi) ** 2);
  const p = (rc + heightKm) * Math.cos(phi), z = (rc * (1 - e2) + heightKm) * Math.sin(phi);
  const r = Math.hypot(p, z), phiC = Math.asin(z / r);
  const s = Math.sin(phiC), c = Math.cos(phiC);

  // Schmidt semi-normalised P[n][m](sin phi') and its derivative with respect to phi'
  const P = [], dP = [];
  for (let n = 0; n <= N; n++) { P.push(new Float64Array(n + 1)); dP.push(new Float64Array(n + 1)); }
  P[0][0] = 1;
  for (let n = 1; n <= N; n++) {
    for (let m = 0; m <= n; m++) {
      if (n === m) {
        const k = n === 1 ? 1 : Math.sqrt((2 * n - 1) / (2 * n));
        P[n][n] = k * c * P[n - 1][n - 1];
        dP[n][n] = k * (c * dP[n - 1][n - 1] - s * P[n - 1][n - 1]);
      } else {
        const k = Math.sqrt(n * n - m * m);
        const a = (2 * n - 1) / k, b = n - 2 >= m ? Math.sqrt((n - 1) ** 2 - m * m) / k : 0;
        const p2 = n - 2 >= m ? P[n - 2][m] : 0, d2 = n - 2 >= m ? dP[n - 2][m] : 0;
        P[n][m] = a * s * P[n - 1][m] - b * p2;
        dP[n][m] = a * (s * dP[n - 1][m] + c * P[n - 1][m]) - b * d2;
      }
    }
  }

  let xc = 0, yc = 0, zc = 0;
  for (let n = 1; n <= N; n++) {
    const scale = (REF / r) ** (n + 2);
    for (let m = 0; m <= n; m++) {
      const cm = Math.cos(m * lam), sm = Math.sin(m * lam);
      const along = g[n][m] * cm + hh[n][m] * sm;
      xc -= scale * along * dP[n][m];
      yc += scale * m * (g[n][m] * sm - hh[n][m] * cm) * P[n][m];
      zc -= (n + 1) * scale * along * P[n][m];
    }
  }
  yc /= c;
  // back to the geodetic frame: a rotation by the difference of the two latitudes
  const d = phiC - phi;
  return { x: xc * Math.cos(d) - zc * Math.sin(d), y: yc, z: xc * Math.sin(d) + zc * Math.cos(d) };
}

export function declination(model, latitude, longitude, heightKm, year) {
  const lat = Math.max(-89.999, Math.min(89.999, latitude));   // the east component is undefined at the poles
  const f = field(model, lat, longitude, heightKm, year);
  return Math.atan2(f.y, f.x) / RAD;
}

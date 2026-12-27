// label_track.json access: per-frame anchor positions + smoothed visibility.
import { clamp01 } from './util.js';

const FADE_FRAMES = 5; // visibility cross-fade half-window (frames)

export class Track {
  constructor(data, spec, W, H) {
    this.W = W; this.H = H;
    this.frames = data?.frames ?? 0;
    this.anchors = {};
    // tracks rendered at another resolution / fps (e.g. Blender --preview at 540x960) are rescaled
    const sx = data?.width ? W / data.width : 1, sy = data?.height ? H / data.height : 1;
    this.rate = data?.fps && spec?.fps ? data.fps / spec.fps : 1;
    const src = data?.anchors || {};
    for (const id in src) {
      const arr = (sx === 1 && sy === 1) ? src[id] : src[id].map((p) => [p[0] * sx, p[1] * sy, p[2]]);
      this.anchors[id] = prepare(arr);
    }
    // Fallback for anchors missing from the track: spec anchor "screen":[u,v] (screen 0..1)
    // or "uv":[u,v] (treated as a static screen position) — handy for previews.
    this.fallback = {};
    for (const a of spec.anchors || []) {
      const p = a.screen || a.uv;
      if (p && !this.anchors[a.id]) this.fallback[a.id] = { x: p[0] * W, y: p[1] * H, v: 1 };
    }
  }
  has(id) { return !!(this.anchors[id] || this.fallback[id]); }
  at(id, i) {
    const a = this.anchors[id];
    if (!a) {
      if (this.fallback[id]) return this.fallback[id];
      return null;
    }
    const k = Math.min(Math.max(0, Math.round(i * this.rate)), a.n - 1);
    return { x: a.x[k], y: a.y[k], v: a.v[k] };
  }
}

function prepare(arr) {
  const n = arr.length;
  const x = new Float64Array(n), y = new Float64Array(n), raw = new Float64Array(n), v = new Float64Array(n);
  let lx = null, ly = null;
  for (let i = 0; i < n; i++) {
    const [px, py, vis] = arr[i];
    const ok = Number.isFinite(px) && Number.isFinite(py);
    if (ok && (vis ?? 1)) { lx = px; ly = py; }
    // hold the last good position while hidden / invalid so fades don't fly away
    x[i] = ok && (vis ?? 1) ? px : (lx ?? (ok ? px : 0));
    y[i] = ok && (vis ?? 1) ? py : (ly ?? (ok ? py : 0));
    raw[i] = ok && (vis ?? 1) ? 1 : 0;
  }
  // back-fill leading hidden frames with the first good position
  let first = raw.findIndex((r) => r === 1);
  if (first > 0) for (let i = 0; i < first; i++) { x[i] = x[first]; y[i] = y[first]; }
  for (let i = 0; i < n; i++) {
    let s = 0, c = 0;
    for (let j = i - FADE_FRAMES; j <= i + FADE_FRAMES; j++) {
      if (j < 0 || j >= n) continue;
      s += raw[j]; c++;
    }
    // box-filtered visibility, eased; hidden frames fade to 0 quickly
    const f = clamp01(s / c);
    const e = raw[i] ? f : f * 0.5;
    v[i] = e * e * (3 - 2 * e);
  }
  return { n, x, y, v };
}

// Resolve a point: overlay[anchorKey] (anchor id) or overlay[pointKey] ([u,v] 0..1 or px).
export function resolvePoint(ov, anchorKey, pointKey, track, i, W, H) {
  const id = ov[anchorKey];
  if (id) {
    const p = track.at(id, i);
    if (p) return p;
  }
  const pt = ov[pointKey];
  if (Array.isArray(pt)) {
    const norm = Math.abs(pt[0]) <= 1.5 && Math.abs(pt[1]) <= 1.5;
    return { x: norm ? pt[0] * W : pt[0], y: norm ? pt[1] * H : pt[1], v: 1 };
  }
  return null;
}

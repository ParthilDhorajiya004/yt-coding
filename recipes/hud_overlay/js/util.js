// Shared helpers for hud_overlay elements.

// Instagram Reels 1080x1920 safe zones (px). Text boxes are clamped inside these.
// top: status bar / reel header, bottom: caption + audio row + nav,
// right: like/comment/share button column, left: small breathing margin.
export const SAFE = { top: 220, bottom: 380, right: 140, left: 60 };

export function safeRect(W, H) {
  return { x0: SAFE.left, y0: SAFE.top, x1: W - SAFE.right, y1: H - SAFE.bottom };
}

// Clamp a box (top-left x,y + size) into rect r.
export function clampBox(x, y, w, h, r) {
  x = Math.min(Math.max(x, r.x0), Math.max(r.x0, r.x1 - w));
  y = Math.min(Math.max(y, r.y0), Math.max(r.y0, r.y1 - h));
  return [x, y];
}

const SVGNS = 'http://www.w3.org/2000/svg';
export function svg(tag, attrs = {}, parent = null) {
  const n = document.createElementNS(SVGNS, tag);
  for (const k in attrs) n.setAttribute(k, attrs[k]);
  if (parent) parent.appendChild(n);
  return n;
}
export function div(cls, parent = null, html = null) {
  const n = document.createElement('div');
  if (cls) n.className = cls;
  if (html != null) n.innerHTML = html;
  if (parent) parent.appendChild(n);
  return n;
}
export function esc(s) {
  return String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
}

export function hexRgb(hex) {
  let h = String(hex || '#ffffff').replace('#', '');
  if (h.length === 3) h = h.split('').map((c) => c + c).join('');
  const n = parseInt(h, 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}
export function rgbStr(hex) { return hexRgb(hex).join(', '); }
export function setColorVars(node, hex) {
  node.style.setProperty('--c', hex);
  node.style.setProperty('--c-rgb', rgbStr(hex));
}

export const clamp01 = (v) => Math.min(1, Math.max(0, v));
export const lerp = (a, b, t) => a + (b - a) * t;
export const frac = (v) => v - Math.floor(v);
export function dist(a, b) { return Math.hypot(b.x - a.x, b.y - a.y); }
export function polyLen(pts) {
  let L = 0;
  for (let i = 1; i < pts.length; i++) L += dist(pts[i - 1], pts[i]);
  return L;
}
export function polyD(pts) {
  return pts.map((p, i) => `${i ? 'L' : 'M'}${p.x.toFixed(2)},${p.y.toFixed(2)}`).join(' ');
}

// "15 m" -> {pre:"", num:15, unit:"m", dec:0}; "~3,680 m" -> {pre:"~", num:3680, unit:"m"}
export function parseValue(text) {
  const m = String(text || '').match(/^\s*([^\d\-+.]*?)\s*([-+]?[\d,]*\.?\d+)\s*(.*)$/);
  if (!m) return null;
  const raw = m[2].replace(/,/g, '');
  const dec = raw.includes('.') ? raw.split('.')[1].length : 0;
  return { pre: m[1], num: parseFloat(raw), unit: m[3], dec, grouped: m[2].includes(',') };
}

export function fmtNumber(v, dec = 0, locale = 'en-US', grouped = true) {
  return new Intl.NumberFormat(locale, {
    minimumFractionDigits: dec, maximumFractionDigits: dec, useGrouping: grouped,
  }).format(v);
}

// in/out durations scaled to the element's life so short elements still finish.
export function inOut(ov, inMax = 0.6, outMax = 0.35) {
  const d = Math.max(0.05, (ov.end ?? 1e9) - (ov.start ?? 0));
  return { inD: Math.min(inMax, d * 0.35), outD: Math.min(outMax, d * 0.2) };
}

// Split text into words; "*word*" marks a highlight.
export function splitWords(text, highlight = []) {
  const hs = new Set((highlight || []).map((h) => normWord(h)));
  return String(text || '').trim().split(/\s+/).filter(Boolean).map((w) => {
    const star = /^\*.+\*[^\s]*$/.test(w) || /^\*.+\*$/.test(w);
    const clean = w.replace(/\*/g, '');
    return { text: clean, hl: star || hs.has(normWord(clean)) };
  });
}
export function normWord(w) {
  return String(w).replace(/[*.,!?;:"'“”‘’()।॥]/g, '').toLowerCase();
}
export function graphemes(s) {
  try {
    return [...new Intl.Segmenter(undefined, { granularity: 'grapheme' }).segment(s)].length;
  } catch (e) { return [...s].length; }
}

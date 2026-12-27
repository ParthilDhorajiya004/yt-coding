// measure: thin dimension line between two anchors with end ticks + counting value label.
import { svg, div, esc, clampBox, parseValue, fmtNumber, inOut, clamp01 } from '../util.js';
import { resolvePoint } from '../track.js';

export function createMeasure(ov, ctx) {
  const { svgLayer, htmlLayer, track, tl, W, H, safe } = ctx;
  const color = ov.color || '#FFFFFF';
  const g = svg('g', { filter: 'url(#shadow)' }, svgLayer);
  const ext = svg('path', { fill: 'none', stroke: color, 'stroke-width': 1, 'stroke-dasharray': '4 5', opacity: 0.6 }, g);
  const line = svg('path', { fill: 'none', stroke: color, 'stroke-width': ov.line_width ?? 2, 'stroke-linecap': 'round' }, g);
  const tickA = svg('path', { fill: 'none', stroke: color, 'stroke-width': 2, 'stroke-linecap': 'round' }, g);
  const tickB = svg('path', { fill: 'none', stroke: color, 'stroke-width': 2, 'stroke-linecap': 'round' }, g);
  const dotB = svg('circle', { r: 4, fill: color }, g);

  const val = parseValue(ov.text);
  const box = div('hud-measure', htmlLayer);
  let numEl = null;
  if (val && ov.count !== false) {
    box.innerHTML = `${val.pre ? `<span class="pre">${esc(val.pre)}</span>` : ''}<span class="num"></span>${val.unit ? `<span class="unit">${esc(val.unit)}</span>` : ''}`;
    numEl = box.querySelector('.num');
    numEl.textContent = fmtNumber(val.num, val.dec, ov.locale || 'en-US', val.grouped);
  } else {
    box.innerHTML = `<span class="num">${esc(ov.text || '')}</span>`;
  }
  if (ov.color) box.style.color = ov.color;
  box.style.opacity = 0;
  let bw = 0, bh = 0;
  const st = { draw: 0, lab: 0, fade: 1 };

  return {
    layout() { bw = box.offsetWidth; bh = box.offsetHeight; },
    build() {
      const { inD, outD } = inOut(ov, 1.0);
      tl.fromTo(st, { draw: 0 }, { draw: 1, duration: inD, ease: 'power3.inOut', immediateRender: false }, ov.start);
      tl.fromTo(st, { lab: 0 }, { lab: 1, duration: 0.3, ease: 'power2.out', immediateRender: false }, ov.start + inD * 0.15);
      tl.fromTo(st, { fade: 1 }, { fade: 0, duration: outD, ease: 'power2.in', immediateRender: false }, ov.end - outD);
    },
    update(i, t) {
      const A = resolvePoint(ov, 'from_anchor', 'from', track, i, W, H);
      const B = resolvePoint(ov, 'to_anchor', 'to', track, i, W, H);
      const live = t >= ov.start && t <= ov.end && A && B;
      if (!live) { g.style.display = 'none'; box.style.opacity = 0; return; }
      g.style.display = '';
      const off = ov.offset || [0, 0];                // shift the dimension line off the subject (px)
      const a = { x: A.x + off[0], y: A.y + off[1] }, b = { x: B.x + off[0], y: B.y + off[1] };
      const L = Math.hypot(b.x - a.x, b.y - a.y) || 1;
      const ux = (b.x - a.x) / L, uy = (b.y - a.y) / L, nx = -uy, ny = ux;
      const d = clamp01(st.draw);
      const e = { x: a.x + (b.x - a.x) * d, y: a.y + (b.y - a.y) * d };
      line.setAttribute('d', `M${a.x.toFixed(2)},${a.y.toFixed(2)} L${e.x.toFixed(2)},${e.y.toFixed(2)}`);
      const tk = ov.tick ?? 13;
      const tickAt = (p) => `M${(p.x - nx * tk).toFixed(2)},${(p.y - ny * tk).toFixed(2)} L${(p.x + nx * tk).toFixed(2)},${(p.y + ny * tk).toFixed(2)}`;
      tickA.setAttribute('d', tickAt(a));
      tickB.setAttribute('d', tickAt(e));
      dotB.setAttribute('cx', e.x); dotB.setAttribute('cy', e.y);
      dotB.setAttribute('opacity', d > 0.02 ? 1 : 0);
      if (off[0] || off[1]) {
        ext.setAttribute('d', `M${A.x},${A.y} L${a.x},${a.y} M${B.x},${B.y} L${(B.x + off[0] * d)},${(B.y + off[1] * d)}`);
        ext.style.display = '';
      } else ext.style.display = 'none';
      const op = st.fade * Math.min(A.v ?? 1, B.v ?? 1);
      g.style.opacity = op;
      if (numEl && val) numEl.textContent = fmtNumber(val.num * d, val.dec, ov.locale || 'en-US', val.grouped);
      // label rides the moving end (or sits at the middle), on the chosen side of the line
      const at = ov.label_at || 'end';
      const P = at === 'mid' ? { x: (a.x + e.x) / 2, y: (a.y + e.y) / 2 } : e;
      let sideSign = ov.label_side === 'left' ? -1 : ov.label_side === 'right' ? 1 : (P.x + 24 + bw > safe.x1 ? -1 : 1);
      let lx = sideSign > 0 ? P.x + 20 : P.x - 20 - bw;
      let ly = at === 'mid' ? P.y - bh / 2 : P.y - bh * 0.62;
      [lx, ly] = clampBox(lx, ly, bw, bh, safe);
      box.style.opacity = op * clamp01(st.lab);
      box.style.transform = `translate(${lx}px, ${ly}px)`;
    },
  };
}

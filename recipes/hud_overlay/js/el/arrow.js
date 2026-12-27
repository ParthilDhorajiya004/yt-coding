// arrow: glowing beam that draws on from an anchor to a point/anchor, with arrow head + tag.
import { svg, div, esc, clampBox, setColorVars, inOut, clamp01 } from '../util.js';
import { resolvePoint } from '../track.js';

function qPoint(p0, c, p2, u) {
  const m = 1 - u;
  return { x: m * m * p0.x + 2 * m * u * c.x + u * u * p2.x, y: m * m * p0.y + 2 * m * u * c.y + u * u * p2.y };
}
function qTan(p0, c, p2, u) {
  return { x: 2 * (1 - u) * (c.x - p0.x) + 2 * u * (p2.x - c.x), y: 2 * (1 - u) * (c.y - p0.y) + 2 * u * (p2.y - c.y) };
}

export function createArrow(ov, ctx) {
  const { svgLayer, htmlLayer, track, tl, W, H, safe, style } = ctx;
  const color = ov.color || style.accent;
  const width = ov.width ?? 6;
  const g = svg('g', {}, svgLayer);
  const glow = svg('path', { fill: 'none', stroke: color, 'stroke-width': width * 3.2, 'stroke-linecap': 'round', opacity: 0.8, filter: 'url(#glow-l)' }, g);
  const body = svg('path', { fill: 'none', stroke: color, 'stroke-width': width, 'stroke-linecap': 'round' }, g);
  const core = svg('path', { fill: 'none', stroke: '#FFFFFF', 'stroke-width': Math.max(1.2, width * 0.38), 'stroke-linecap': 'round', opacity: 0.92 }, g);
  const spark = svg('path', { fill: 'none', stroke: '#FFFFFF', 'stroke-width': width * 1.4, 'stroke-linecap': 'round', filter: 'url(#glow-s)', opacity: 0 }, g);
  const head = svg('g', {}, g);
  const hs = (ov.head_size ?? 1) * (10 + width * 3);
  svg('path', { d: `M${hs * 0.25},0 L${-hs},${-hs * 0.55} L${-hs * 0.7},0 L${-hs},${hs * 0.55} Z`, fill: color, opacity: 0.6, filter: 'url(#glow-l)' }, head);
  svg('path', { d: `M${hs * 0.25},0 L${-hs},${-hs * 0.55} L${-hs * 0.7},0 L${-hs},${hs * 0.55} Z`, fill: color, stroke: 'rgba(255,255,255,0.85)', 'stroke-width': 1.2, 'stroke-linejoin': 'round' }, head);

  let tag = null, tw = 0, th = 0;
  if (ov.text) {
    const tagStyle = ov.text_style || 'gold';       // gold | plain
    if (tagStyle === 'gold') {
      tag = div('hud-tag gold small3d', htmlLayer, `<span class="back">${esc(ov.text)}</span><span class="front">${esc(ov.text)}</span>`);
    } else {
      tag = div('hud-tag plain', htmlLayer, esc(ov.text));
      setColorVars(tag, color);
    }
    if (ov.font_size) tag.style.fontSize = ov.font_size + 'px';
    tag.style.opacity = 0;
  }
  const st = { draw: 0, tag: 0, fade: 1 };

  return {
    layout() { if (tag) { tw = tag.offsetWidth; th = tag.offsetHeight; } },
    build() {
      const { inD, outD } = inOut(ov, 1.1);
      tl.fromTo(st, { draw: 0 }, { draw: 1, duration: ov.draw_duration ?? inD, ease: 'power2.inOut', immediateRender: false }, ov.start);
      tl.fromTo(st, { tag: 0 }, { tag: 1, duration: 0.35, ease: 'power3.out', immediateRender: false }, ov.start + (ov.draw_duration ?? inD) * 0.85);
      tl.fromTo(st, { fade: 1 }, { fade: 0, duration: outD, ease: 'power2.in', immediateRender: false }, ov.end - outD);
    },
    update(i, t) {
      const live = t >= ov.start && t <= ov.end;
      const a = resolvePoint(ov, 'from_anchor', 'from', track, i, W, H);
      const b = resolvePoint(ov, 'to_anchor', 'to', track, i, W, H);
      if (!live || !a || !b) { g.style.display = 'none'; if (tag) tag.style.opacity = 0; return; }
      g.style.display = '';
      const vis = Math.min(a.v ?? 1, b.v ?? 1);
      const len0 = Math.hypot(b.x - a.x, b.y - a.y) || 1;
      const ux = (b.x - a.x) / len0, uy = (b.y - a.y) / len0;
      const gap = ov.gap ?? 16;
      const p0 = { x: a.x + ux * gap, y: a.y + uy * gap };
      const p2 = { x: b.x - ux * (ov.to_anchor ? gap : 0), y: b.y - uy * (ov.to_anchor ? gap : 0) };
      const bend = ov.curve ?? 0;                     // + bends left of travel, - right (fraction of length)
      const c = { x: (p0.x + p2.x) / 2 - uy * bend * len0, y: (p0.y + p2.y) / 2 + ux * bend * len0 };
      const d = clamp01(st.draw);
      // exact partial quadratic (de Casteljau split at d)
      const c1 = { x: p0.x + (c.x - p0.x) * d, y: p0.y + (c.y - p0.y) * d };
      const e = qPoint(p0, c, p2, d);
      const tan = qTan(p0, c, p2, Math.max(d, 0.001));
      const ang = Math.atan2(tan.y, tan.x) * 180 / Math.PI;
      // pull the visible line back under the head so the tip stays sharp
      const tl_ = Math.hypot(tan.x, tan.y) || 1;
      const back = Math.min(hs * 0.7, len0 * d);
      const eb = { x: e.x - (tan.x / tl_) * back, y: e.y - (tan.y / tl_) * back };
      const dPart = `M${p0.x.toFixed(2)},${p0.y.toFixed(2)} Q${c1.x.toFixed(2)},${c1.y.toFixed(2)} ${eb.x.toFixed(2)},${eb.y.toFixed(2)}`;
      glow.setAttribute('d', dPart); body.setAttribute('d', dPart); core.setAttribute('d', dPart);
      head.setAttribute('transform', `translate(${e.x.toFixed(2)},${e.y.toFixed(2)}) rotate(${ang.toFixed(2)}) scale(${d > 0.02 ? 1 : 0})`);
      // travelling sparkle after the beam is drawn
      if (d >= 1 && ov.sparkle !== false) {
        const full = `M${p0.x},${p0.y} Q${c.x},${c.y} ${eb.x},${eb.y}`;
        spark.setAttribute('d', full);
        const L = len0 * (1 + Math.abs(bend));
        const seg = Math.min(90, L * 0.18);
        const cyc = ((t - ov.start) * 0.7) % 1;
        spark.setAttribute('stroke-dasharray', `${seg} ${L + seg * 2}`);
        spark.setAttribute('stroke-dashoffset', seg - cyc * (L + seg));
        spark.setAttribute('opacity', 0.75 * Math.sin(Math.PI * cyc));
      } else spark.setAttribute('opacity', 0);
      const op = st.fade * vis;
      g.style.opacity = op;
      if (tag) {
        // tag sits beside the tip, on the side with more room; clamped into the safe zone
        const pos = ov.text_pos || 'end';
        const P = pos === 'start' ? p0 : pos === 'mid' ? qPoint(p0, c, p2, 0.5) : p2;
        // mostly vertical beam -> tag beside the tip; mostly horizontal -> tag beyond the tip
        const T = pos === 'start' ? qTan(p0, c, p2, 0) : pos === 'mid' ? qTan(p0, c, p2, 0.5) : qTan(p0, c, p2, 1);
        let tx, ty;
        if (Math.abs(T.y) >= Math.abs(T.x)) {
          const right = P.x < W * 0.55;
          tx = right ? P.x + hs * 0.6 + 14 : P.x - hs * 0.6 - 14 - tw;
          ty = T.y > 0 ? P.y - th * 0.75 : P.y - th * 0.25;
        } else {
          tx = T.x > 0 ? P.x + hs * 0.5 + 16 : P.x - hs * 0.5 - 16 - tw;
          ty = P.y - th / 2;
        }
        if (ov.text_offset) { tx += ov.text_offset[0]; ty += ov.text_offset[1]; }
        [tx, ty] = clampBox(tx, ty, tw, th, safe);
        const k = clamp01(st.tag);
        tag.style.opacity = op * k;
        tag.style.transform = `translate(${tx}px, ${ty + (1 - k) * 14}px)`;
        tag.style.filter = k < 1 ? `blur(${(1 - k) * 6}px)` : 'none';
      }
    },
  };
}

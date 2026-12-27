// callout: small pill label + thin elbow leader pinned to a tracked anchor.
import { svg, div, esc, clampBox, polyD, polyLen, setColorVars, inOut, frac, clamp01 } from '../util.js';
import { resolvePoint } from '../track.js';

export function createCallout(ov, ctx) {
  const { svgLayer, htmlLayer, track, tl, W, H, safe, style } = ctx;
  const variant = ov.variant || 'glass';            // glass | light | hud
  const hudColor = ov.color || style.hud;
  const lineColor = ov.line_color || (variant === 'hud' ? hudColor : variant === 'light' ? '#FFFFFF' : '#FFFFFF');
  const marker = ov.marker || 'dot';                // dot | pin | none
  const startR = ov.start_radius ?? (marker === 'pin' ? 0 : 12);

  const g = svg('g', { filter: variant === 'hud' ? 'url(#glow-s)' : 'url(#shadow)' }, svgLayer);
  const leader = svg('path', {
    fill: 'none', stroke: lineColor, 'stroke-width': ov.line_width ?? 2,
    'stroke-linecap': 'round', 'stroke-linejoin': 'round',
  }, g);
  const endDot = svg('circle', { r: 3, fill: lineColor }, g);
  const mk = svg('g', {}, g);
  let pulse = null;
  if (marker === 'dot') {
    pulse = svg('circle', { r: 10, fill: 'none', stroke: lineColor, 'stroke-width': 1.5 }, mk);
    svg('circle', { r: 9, fill: 'none', stroke: lineColor, 'stroke-width': 1.5, opacity: 0.9 }, mk);
    svg('circle', { r: 4, fill: lineColor }, mk);
  } else if (marker === 'pin') {
    const pc = ov.pin_color || style.accent;
    svg('ellipse', { cx: 0, cy: 0, rx: 9, ry: 3.5, fill: 'rgba(0,0,0,0.25)' }, mk);
    svg('path', {
      d: 'M0,0 C-4,-12 -16,-22 -16,-36 A16,16 0 1 1 16,-36 C16,-22 4,-12 0,0 Z',
      fill: pc, stroke: 'rgba(255,255,255,0.6)', 'stroke-width': 1,
    }, mk);
    svg('circle', { cx: 0, cy: -36, r: 6, fill: 'rgba(255,255,255,0.9)' }, mk);
  }

  const box = div(`hud-callout v-${variant}`, htmlLayer,
    `<span class="txt">${esc(ov.text || '')}</span>${ov.sub ? `<span class="sub">${esc(ov.sub)}</span>` : ''}`);
  if (variant === 'hud') setColorVars(box, hudColor);
  if (ov.font_size) box.style.fontSize = ov.font_size + 'px';
  box.style.opacity = 0;

  let bw = 0, bh = 0, side = 1;
  const st = { mk: 0, line: 0, pill: 0, fade: 1 };

  return {
    layout() {
      bw = box.offsetWidth; bh = box.offsetHeight;
      const i0 = Math.round(ov.start * ctx.fps);
      const a = resolvePoint(ov, 'anchor', 'at', track, i0, W, H) || { x: W / 2, y: H / 2 };
      if (ov.side === 'left') side = -1;
      else if (ov.side === 'right') side = 1;
      else if (ov.offset) side = Math.sign(ov.offset[0]) || 1;
      else side = a.x + 130 + bw > safe.x1 ? -1 : 1;     // auto: flip when the pill won't fit right
    },
    build() {
      const { inD, outD } = inOut(ov, 0.9);
      const s = ov.start;
      tl.fromTo(st, { mk: 0 }, { mk: 1, duration: inD * 0.45, ease: marker === 'pin' ? 'bounce.out' : 'back.out(2.2)', immediateRender: false }, s);
      tl.fromTo(st, { line: 0 }, { line: 1, duration: inD * 0.5, ease: 'power2.inOut', immediateRender: false }, s + inD * 0.2);
      tl.fromTo(st, { pill: 0 }, { pill: 1, duration: inD * 0.45, ease: 'power3.out', immediateRender: false }, s + inD * 0.55);
      tl.fromTo(st, { fade: 1 }, { fade: 0, duration: outD, ease: 'power2.in', immediateRender: false }, ov.end - outD);
    },
    update(i, t) {
      const a = resolvePoint(ov, 'anchor', 'at', track, i, W, H);
      const live = t >= ov.start && t <= ov.end && a;
      if (!live) { g.style.display = 'none'; box.style.opacity = 0; return; }
      g.style.display = '';
      const vis = a.v ?? 1;
      const op = st.fade * vis;
      const off = ov.offset || [125 * side, -125];
      // pin tip is the anchor; leader leaves from the pin head
      const ax = a.x, ay = a.y - (marker === 'pin' ? 36 : 0);
      let attX = ax + off[0], attY = ay + off[1];
      let bx = side > 0 ? attX + 12 : attX - 12 - bw;
      let by = attY - bh / 2;
      [bx, by] = clampBox(bx, by, bw, bh, safe);
      attX = side > 0 ? bx - 12 : bx + bw + 12;
      attY = by + bh / 2;
      const elbow = { x: attX - side * Math.min(34, Math.abs(attX - ax) * 0.4), y: attY };
      const dx = elbow.x - ax, dy = elbow.y - ay, dl = Math.hypot(dx, dy) || 1;
      const sR = marker === 'pin' ? 17 : startR;
      const p0 = { x: ax + (dx / dl) * sR, y: ay + (dy / dl) * sR };
      const pts = [p0, elbow, { x: attX, y: attY }];
      const L = polyLen(pts);
      leader.setAttribute('d', polyD(pts));
      leader.setAttribute('stroke-dasharray', `${L} ${L + 10}`);
      leader.setAttribute('stroke-dashoffset', L * (1 - st.line));
      endDot.setAttribute('cx', attX); endDot.setAttribute('cy', attY);
      endDot.setAttribute('opacity', st.line > 0.98 ? 1 : 0);
      const ms = st.mk;
      if (marker === 'pin') mk.setAttribute('transform', `translate(${a.x},${a.y - (1 - Math.min(ms, 1)) * 60}) scale(${0.6 + 0.4 * Math.min(ms, 1)})`);
      else mk.setAttribute('transform', `translate(${a.x},${a.y}) scale(${ms})`);
      if (pulse) {
        const p = frac((t - ov.start) * 0.9);
        pulse.setAttribute('r', 9 + 16 * p);
        pulse.setAttribute('opacity', (1 - p) * 0.8);
      }
      g.style.opacity = op;
      const pv = clamp01(st.pill);
      box.style.opacity = op * pv;
      const clip = (1 - pv) * 100;
      box.style.clipPath = side > 0 ? `inset(-20px ${clip}% -20px -20px round 999px)` : `inset(-20px -20px -20px ${clip}% round 999px)`;
      box.style.transform = `translate(${bx + side * (1 - pv) * -10}px, ${by}px)`;
    },
  };
}

// scan_ring: holographic target reticle locked to an anchor. Centre stays clear.
import { svg, div, esc, clampBox, polyD, polyLen, setColorVars, inOut, frac, clamp01 } from '../util.js';
import { resolvePoint } from '../track.js';

function arcD(r, a0, a1) {
  const p = (a) => [r * Math.cos(a), r * Math.sin(a)];
  const [x0, y0] = p(a0), [x1, y1] = p(a1);
  return `M${x0.toFixed(2)},${y0.toFixed(2)} A${r},${r} 0 ${a1 - a0 > Math.PI ? 1 : 0} 1 ${x1.toFixed(2)},${y1.toFixed(2)}`;
}

export function createScanRing(ov, ctx) {
  const { svgLayer, htmlLayer, track, tl, W, H, safe, style } = ctx;
  const color = ov.color || style.hud;
  const R = ov.radius ?? 110;
  const root = svg('g', { filter: 'url(#glow-s)' }, svgLayer);
  const inner = svg('g', {}, root);
  const C = 2 * Math.PI;

  // outer ring (drawn on)
  const outer = svg('circle', { r: R, fill: 'none', stroke: color, 'stroke-width': 1.6, opacity: 0.95 }, inner);
  const outerL = C * R;
  // tick ring (rotates slowly)
  const ticksG = svg('g', {}, inner);
  let td = '';
  for (let k = 0; k < 72; k++) {
    const a = (k / 72) * C, long = k % 6 === 0;
    const r0 = R + 7, r1 = R + (long ? 17 : 11);
    td += `M${(r0 * Math.cos(a)).toFixed(2)},${(r0 * Math.sin(a)).toFixed(2)} L${(r1 * Math.cos(a)).toFixed(2)},${(r1 * Math.sin(a)).toFixed(2)} `;
  }
  svg('path', { d: td, stroke: color, 'stroke-width': 1.1, opacity: 0.55, fill: 'none' }, ticksG);
  // three bold arc segments (counter-rotating)
  const arcsG = svg('g', {}, inner);
  for (let k = 0; k < 3; k++) {
    const a0 = (k / 3) * C + 0.15;
    svg('path', { d: arcD(R * 0.8, a0, a0 + C / 3 - 0.75), stroke: color, 'stroke-width': 3.2, fill: 'none', 'stroke-linecap': 'round', opacity: 0.9 }, arcsG);
  }
  // wide outer bracket arcs
  const brG = svg('g', {}, inner);
  for (let k = 0; k < 4; k++) {
    const a0 = (k / 4) * C + C / 8 - 0.32;
    svg('path', { d: arcD(R * 1.32, a0, a0 + 0.64), stroke: color, 'stroke-width': 2, fill: 'none', 'stroke-linecap': 'round', opacity: 0.7 }, brG);
  }
  // inner dashed ring
  svg('circle', { r: R * 0.5, fill: 'none', stroke: color, 'stroke-width': 1, 'stroke-dasharray': '3 7', opacity: 0.7 }, inner);
  // cardinal crosshair ticks (outside the inner ring, centre left clear)
  let cd = '';
  for (let k = 0; k < 4; k++) {
    const a = (k / 4) * C, c = Math.cos(a), s = Math.sin(a);
    cd += `M${(c * (R + 20)).toFixed(1)},${(s * (R + 20)).toFixed(1)} L${(c * (R + 40)).toFixed(1)},${(s * (R + 40)).toFixed(1)} `;
    cd += `M${(c * R * 0.56).toFixed(1)},${(s * R * 0.56).toFixed(1)} L${(c * R * 0.68).toFixed(1)},${(s * R * 0.68).toFixed(1)} `;
  }
  svg('path', { d: cd, stroke: color, 'stroke-width': 1.8, fill: 'none', 'stroke-linecap': 'round' }, inner);
  const dot = svg('circle', { r: 3.2, fill: color }, inner);
  // expanding pulse rings
  const pulses = [0, 1].map(() => svg('circle', { r: R, fill: 'none', stroke: color, 'stroke-width': 1.4 }, root));

  // optional label: hud pill on a leader off the ring at 45°
  let tag = null, tw = 0, th = 0, leader = null;
  if (ov.text) {
    leader = svg('path', { fill: 'none', stroke: color, 'stroke-width': 1.6 }, root);
    tag = div('hud-callout v-hud', htmlLayer, esc(ov.text));
    setColorVars(tag, color);
    tag.style.opacity = 0;
  }
  const st = { k: 0, draw: 0, tag: 0, fade: 1 };

  return {
    layout() { if (tag) { tw = tag.offsetWidth; th = tag.offsetHeight; } },
    build() {
      const { inD, outD } = inOut(ov, 0.8);
      tl.fromTo(st, { k: 0 }, { k: 1, duration: inD, ease: 'expo.out', immediateRender: false }, ov.start);
      tl.fromTo(st, { draw: 0 }, { draw: 1, duration: inD * 1.2, ease: 'power2.inOut', immediateRender: false }, ov.start);
      tl.fromTo(st, { tag: 0 }, { tag: 1, duration: 0.4, ease: 'power3.out', immediateRender: false }, ov.start + inD * 0.8);
      tl.fromTo(st, { fade: 1 }, { fade: 0, duration: outD, ease: 'power2.in', immediateRender: false }, ov.end - outD);
    },
    update(i, t) {
      const a = resolvePoint(ov, 'anchor', 'at', track, i, W, H);
      const live = t >= ov.start && t <= ov.end && a;
      if (!live) { root.style.display = 'none'; if (tag) tag.style.opacity = 0; return; }
      root.style.display = '';
      const lt = t - ov.start;
      const sc = (ov.scale ?? 1) * (1.45 - 0.45 * st.k);
      root.setAttribute('transform', `translate(${a.x.toFixed(2)},${a.y.toFixed(2)})`);
      inner.setAttribute('transform', `scale(${sc.toFixed(4)})`);
      outer.setAttribute('stroke-dasharray', `${outerL} ${outerL}`);
      outer.setAttribute('stroke-dashoffset', outerL * (1 - st.draw));
      outer.setAttribute('transform', 'rotate(-90)');
      ticksG.setAttribute('transform', `rotate(${(lt * 14).toFixed(2)})`);
      arcsG.setAttribute('transform', `rotate(${(-lt * 40 - 60 * (1 - st.k)).toFixed(2)})`);
      brG.setAttribute('transform', `rotate(${(lt * 22 + 45 * (1 - st.k)).toFixed(2)})`);
      ticksG.setAttribute('opacity', st.draw); arcsG.setAttribute('opacity', st.k); brG.setAttribute('opacity', st.k * 0.9);
      pulses.forEach((p, k) => {
        const f = frac(lt * 0.75 + k * 0.5);
        p.setAttribute('r', (R * (0.55 + 0.95 * f) * (ov.scale ?? 1)).toFixed(2));
        p.setAttribute('opacity', (0.55 * (1 - f) * st.k).toFixed(3));
      });
      dot.setAttribute('opacity', 0.6 + 0.4 * Math.sin(lt * 6));
      const op = st.fade * (a.v ?? 1) * Math.min(1, st.k * 1.6);
      root.style.opacity = op;
      if (tag) {
        const ang = (ov.text_angle ?? -40) * Math.PI / 180;
        const r0 = R * 1.36 * (ov.scale ?? 1);
        const p0 = { x: a.x + Math.cos(ang) * r0, y: a.y + Math.sin(ang) * r0 };
        const dir = Math.cos(ang) >= 0 ? 1 : -1;
        const p1 = { x: p0.x + Math.cos(ang) * 60, y: p0.y + Math.sin(ang) * 60 };
        let tx = dir > 0 ? p1.x + 30 : p1.x - 30 - tw, ty = p1.y - th / 2;
        [tx, ty] = clampBox(tx, ty, tw, th, safe);
        const p2 = { x: dir > 0 ? tx : tx + tw, y: ty + th / 2 };
        const pts = [
          { x: p0.x - a.x, y: p0.y - a.y }, { x: p1.x - a.x, y: p1.y - a.y }, { x: p2.x - a.x, y: p2.y - a.y },
        ];
        const L = polyLen(pts);
        leader.setAttribute('d', polyD(pts));
        leader.setAttribute('stroke-dasharray', `${L} ${L}`);
        leader.setAttribute('stroke-dashoffset', L * (1 - clamp01(st.tag * 1.6)));
        const k = clamp01(st.tag * 1.6 - 0.6);
        tag.style.opacity = op * k;
        tag.style.transform = `translate(${tx}px, ${ty}px)`;
        tag.style.clipPath = dir > 0 ? `inset(-20px ${(1 - k) * 100}% -20px -20px)` : `inset(-20px -20px -20px ${(1 - k) * 100}%)`;
      }
    },
  };
}

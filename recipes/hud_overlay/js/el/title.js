// title: bold 3D gold words that pop in word by word, shine once, and lift out.
import { div, esc, clampBox, inOut, clamp01 } from '../util.js';
import { resolvePoint } from '../track.js';

export function createTitle(ov, ctx) {
  const { htmlLayer, track, tl, W, H, safe } = ctx;
  const box = div('hud-title', htmlLayer);
  const size = ov.size ?? 132;
  box.style.fontSize = size + 'px';
  if (ov.uppercase === false) box.style.textTransform = 'none';
  const lines = String(ov.text || '').split('\n');
  const words = [];
  for (const ln of lines) {
    const lineEl = div('line', box);
    for (const w of ln.trim().split(/\s+/).filter(Boolean)) {
      const we = div('word gold', lineEl,
        `<span class="back">${esc(w)}</span><span class="front">${esc(w)}</span><span class="shine">${esc(w)}</span>`);
      we.style.display = 'inline-grid';
      words.push({ el: we, shine: we.querySelector('.shine'), st: { k: 0 } });
    }
  }
  let sub = null;
  if (ov.sub) sub = div('sub', box, esc(ov.sub));
  box.style.opacity = 0;
  let bw = 0, bh = 0, scale = 1;
  const st = { fade: 1, shine: 0, lift: 0, sub: 0 };

  return {
    layout() {
      bw = box.offsetWidth; bh = box.offsetHeight;
      const maxW = (safe.x1 - safe.x0);                // auto-shrink long titles into the safe width
      if (bw > maxW) {
        scale = maxW / bw;
        box.style.fontSize = (size * scale) + 'px';
        bw = box.offsetWidth; bh = box.offsetHeight;
      }
    },
    build() {
      const { inD, outD } = inOut(ov, 0.9, 0.45);
      const stagger = Math.min(0.14, inD / Math.max(1, words.length));
      words.forEach((w, n) => {
        tl.fromTo(w.st, { k: 0 }, { k: 1, duration: Math.max(0.3, inD * 0.7), ease: 'expo.out', immediateRender: false }, ov.start + n * stagger);
      });
      const after = ov.start + inD + words.length * stagger * 0.5;
      if (ov.shine !== false) tl.fromTo(st, { shine: 0 }, { shine: 1, duration: 0.9, ease: 'power1.inOut', immediateRender: false }, after);
      if (sub) tl.fromTo(st, { sub: 0 }, { sub: 1, duration: 0.4, ease: 'power2.out', immediateRender: false }, ov.start + inD * 0.7);
      tl.fromTo(st, { fade: 1, lift: 0 }, { fade: 0, lift: 1, duration: outD, ease: 'power2.in', immediateRender: false }, ov.end - outD);
    },
    update(i, t) {
      const live = t >= ov.start && t <= ov.end;
      if (!live) { box.style.opacity = 0; return; }
      let cx = W / 2, cy;
      const a = resolvePoint(ov, 'anchor', 'at', track, i, W, H);
      let vis = 1;
      if (a) { const off = ov.offset || [0, -200]; cx = a.x + off[0]; cy = a.y + off[1]; vis = a.v ?? 1; }
      else {
        const pos = ov.position || 'upper';
        cy = pos === 'center' ? H * 0.42 : pos === 'lower' ? safe.y1 - 60 - bh / 2 : safe.y0 + 70 + bh / 2;
      }
      let x = cx - bw / 2, y = cy - bh / 2;
      [x, y] = clampBox(x, y, bw, bh, safe);
      box.style.opacity = st.fade * vis;
      box.style.transform = `translate(${x}px, ${(y - st.lift * 30).toFixed(2)}px)`;
      box.style.filter = st.lift > 0 ? `blur(${(st.lift * 8).toFixed(2)}px)` : 'none';
      for (const w of words) {
        const k = clamp01(w.st.k);
        w.el.style.opacity = clamp01(k * 1.8);
        w.el.style.transform = `translateY(${((1 - k) * 46).toFixed(2)}px) scale(${(1.35 - 0.35 * k).toFixed(4)})`;
        w.el.style.filter = k < 1 ? `blur(${((1 - k) * 14).toFixed(2)}px)` : 'none';
        w.shine.style.backgroundPosition = `${(100 - st.shine * 100) * 1.5 + 0}% 0`;
        w.shine.style.opacity = st.shine > 0 && st.shine < 1 ? 1 : 0;
      }
      if (sub) {
        sub.style.opacity = clamp01(st.sub);
        sub.style.letterSpacing = `${0.32 + (1 - st.sub) * 0.25}em`;
      }
    },
  };
}

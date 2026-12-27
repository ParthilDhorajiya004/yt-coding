// caption: short-phrase / word-by-word captions in the lower or upper safe zone, key words highlighted.
import { div, esc, splitWords, graphemes, inOut, clamp01 } from '../util.js';

export function createCaption(ov, ctx) {
  const { htmlLayer, tl, W, safe } = ctx;
  const mode = ov.mode || 'phrase';                 // phrase | word | karaoke
  const maxWords = mode === 'word' ? 1 : (ov.max_words ?? 3);

  // word timings: explicit ov.words [{text,start,end}] (shot seconds) or spread by length
  let words;
  if (Array.isArray(ov.words) && ov.words.length) {
    const hs = splitWords(ov.words.map((w) => w.text).join(' '), ov.highlight);
    words = ov.words.map((w, n) => ({ text: hs[n]?.text ?? w.text, hl: hs[n]?.hl || !!w.highlight, start: w.start, end: w.end }));
  } else {
    words = splitWords(ov.text, ov.highlight);
    const span = Math.max(0.2, ov.end - ov.start - 0.1);
    const wts = words.map((w) => graphemes(w.text) + 2);
    const tot = wts.reduce((s, v) => s + v, 0) || 1;
    let acc = ov.start;
    words.forEach((w, n) => { w.start = acc; acc += (wts[n] / tot) * span; w.end = acc; });
  }

  // chunks: groups of <= maxWords; a highlighted word or trailing punctuation closes a chunk early
  const chunks = [];
  if (mode === 'karaoke') chunks.push(words.slice());
  else {
    let cur = [];
    for (const w of words) {
      cur.push(w);
      if (cur.length >= maxWords || /[.,!?।]$/.test(w.text)) { chunks.push(cur); cur = []; }
    }
    if (cur.length) chunks.push(cur);
  }

  const els = chunks.map((ws, n) => {
    const el = div(`hud-caption${ov.box ? ' boxed' : ''}`, htmlLayer);
    if (ov.size) el.style.fontSize = ov.size + 'px';
    const inner = div('inner', el);
    const wEls = ws.map((w) => {
      const s = document.createElement('span');
      s.className = 'w' + (w.hl ? ' hl' : '');
      s.textContent = w.text;
      inner.appendChild(s);
      return s;
    });
    el.style.opacity = 0;
    const start = ws[0].start;
    const end = n < chunks.length - 1 ? chunks[n + 1][0].start : ov.end;
    return { el, wEls, ws, start, end, st: { k: 0, out: 1 }, h: 0, w: 0 };
  });

  return {
    layout() {
      for (const c of els) {
        const maxW = 2 * Math.min(W / 2 - safe.x0, safe.x1 - W / 2);   // centred and inside both margins
        c.el.style.width = maxW + 'px';
        c.w = maxW; c.h = c.el.offsetHeight;
      }
    },
    build() {
      const { outD } = inOut(ov, 0.3, 0.25);
      els.forEach((c, n) => {
        tl.fromTo(c.st, { k: 0 }, { k: 1, duration: 0.22, ease: 'back.out(2)', immediateRender: false }, c.start);
        if (n === els.length - 1) tl.fromTo(c.st, { out: 1 }, { out: 0, duration: outD, ease: 'power2.in', immediateRender: false }, ov.end - outD);
      });
    },
    update(i, t) {
      const pos = ov.position || 'lower';
      for (const c of els) {
        const on = t >= c.start && t < c.end + (c === els[els.length - 1] ? 1e-6 : 0) && t <= ov.end;
        if (!on) { c.el.style.opacity = 0; continue; }
        const x = W / 2 - c.w / 2;
        // lower: bottom edge sits 40 px above the bottom safe line; upper: 40 px below top safe line
        const y = pos === 'upper' ? safe.y0 + 40 : pos === 'center' ? (safe.y0 + safe.y1) / 2 - c.h / 2 : safe.y1 - 40 - c.h;
        const k = clamp01(c.st.k);
        c.el.style.opacity = clamp01(c.st.k * 2) * c.st.out;
        c.el.style.transform = `translate(${x}px, ${(y + (1 - k) * 16).toFixed(2)}px) scale(${(0.9 + 0.1 * c.st.k).toFixed(4)})`;
        c.el.style.transformOrigin = '50% 70%';
        c.ws.forEach((w, n) => {
          const we = c.wEls[n];
          if (mode === 'karaoke') {
            const act = t >= w.start;
            we.style.opacity = act ? 1 : 0.45;
            const p = clamp01((t - w.start) / 0.15);
            we.style.transform = act ? `scale(${(1.08 - 0.08 * p).toFixed(4)})` : 'none';
          } else if (w.hl) {
            const p = clamp01((t - c.start - 0.05) / 0.25);
            we.style.transform = `scale(${(1 + 0.12 * Math.sin(Math.PI * p)).toFixed(4)})`;
          }
        });
      }
    },
  };
}

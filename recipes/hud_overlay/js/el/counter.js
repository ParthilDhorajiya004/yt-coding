// counter: big odometer number that rolls up from `from` to `to`.
import { div, esc, clampBox, fmtNumber, inOut, clamp01 } from '../util.js';
import { resolvePoint } from '../track.js';

export function createCounter(ov, ctx) {
  const { htmlLayer, track, tl, W, H, safe, style } = ctx;
  const from = Number(ov.from ?? 0), to = Number(ov.to ?? 0);
  const dec = ov.decimals ?? (String(ov.to).includes('.') ? String(ov.to).split('.')[1].length : 0);
  const locale = ov.locale || 'en-US';             // en-IN gives 1,20,008 grouping
  const finalStr = fmtNumber(to, dec, locale, ov.grouping !== false);

  const box = div(`hud-counter${ov.color === 'gold' ? ' c-gold' : ''}`, htmlLayer);
  if (ov.color && ov.color !== 'gold') box.style.color = ov.color;
  const digits = div('digits', box);
  if (ov.size) digits.style.fontSize = ov.size + 'px';
  if (ov.prefix) div('pre', digits, esc(ov.prefix));
  // build columns; place index counted from the right over digits only
  const cols = [];
  const chars = [...finalStr];
  let place = -dec;
  const placeOf = new Array(chars.length);
  for (let k = chars.length - 1; k >= 0; k--) {
    if (/\d/.test(chars[k])) { placeOf[k] = place; place++; }
  }
  const strip = Array.from({ length: 11 }, (_, n) => `<span>${n % 10}</span>`).join('');
  chars.forEach((ch, k) => {
    if (/\d/.test(ch)) {
      const col = div('col', digits, `<span class="strip">${strip}</span>`);
      cols.push({ el: col, strip: col.firstChild, place: placeOf[k] });
    } else {
      // separators fade with the digit to their right
      const sep = div('sep', digits, esc(ch));
      cols.push({ el: sep, sep: true, place: (placeOf.slice(k + 1).find((p) => p !== undefined) ?? 0) + 1 });
    }
  });
  if (ov.suffix) div('suf', digits, esc(ov.suffix));
  if (ov.label) { div('rule', box); div('lbl', box, esc(ov.label)); }
  const rule = box.querySelector('.rule');
  box.style.opacity = 0;
  const minPlace = -dec;
  let bw = 0, bh = 0;
  const st = { k: 0, v: from, fade: 1 };

  // true odometer: a column only moves while the column below it rolls from 9 to 0
  const digitCols = cols.filter((c) => !c.sep).sort((x, y) => x.place - y.place);
  function setValue(v) {
    const av = Math.abs(v);
    let lowerPos = null;
    for (const c of digitCols) {
      const p10 = Math.pow(10, c.place);
      let pos;
      if (lowerPos === null) pos = (av / p10) % 10;
      else {
        const roll = Math.floor(lowerPos) === 9 ? lowerPos - 9 : 0;
        pos = (Math.floor(av / p10 + 1e-9) % 10) + roll;
      }
      lowerPos = pos;
      c.strip.style.transform = `translateY(${(-pos).toFixed(4)}em)`;
      // hide leading zeros (layout keeps final width so nothing jumps)
      c.el.style.opacity = c.place <= 0 || av >= p10 * 0.999 ? 1 : clamp01((av / p10 - 0.99) * 100);  // appears at roll-over, never as a leading 0
    }
    for (const c of cols) {
      if (!c.sep) continue;
      const p10 = Math.pow(10, c.place);
      c.el.style.opacity = av >= p10 * 0.999 ? 1 : clamp01((av / p10 - 0.99) * 100);
    }
  }

  return {
    layout() { setValue(to); bw = box.offsetWidth; bh = box.offsetHeight; setValue(from); },
    build() {
      const { inD, outD } = inOut(ov, 0.5);
      const roll = ov.roll_duration ?? Math.min(2.2, Math.max(0.6, (ov.end - ov.start) * 0.6));
      tl.fromTo(st, { k: 0 }, { k: 1, duration: inD, ease: 'back.out(1.6)', immediateRender: false }, ov.start);
      tl.fromTo(st, { v: from }, { v: to, duration: roll, ease: 'power3.out', immediateRender: false }, ov.start + inD * 0.3);
      tl.fromTo(st, { fade: 1 }, { fade: 0, duration: outD, ease: 'power2.in', immediateRender: false }, ov.end - outD);
    },
    update(i, t) {
      const live = t >= ov.start && t <= ov.end;
      let a = resolvePoint(ov, 'anchor', 'at', track, i, W, H);
      if (!live) { box.style.opacity = 0; return; }
      let cx, cy, vis = 1;
      if (a) {
        const off = ov.offset || [0, -170];
        cx = a.x + off[0]; cy = a.y + off[1]; vis = a.v ?? 1;
      } else {
        const pos = ov.position || 'center';
        cx = W / 2;
        cy = pos === 'upper' ? safe.y0 + bh / 2 + 40 : pos === 'lower' ? safe.y1 - bh / 2 - 40 : H * 0.42;
      }
      let x = cx - bw / 2, y = cy - bh / 2;
      [x, y] = clampBox(x, y, bw, bh, safe);
      setValue(Math.abs(to - st.v) < 1e-9 ? to : st.v);
      const k = clamp01(st.k);
      box.style.opacity = st.fade * vis * clamp01(st.k * 1.5);
      box.style.transform = `translate(${x}px, ${y}px) scale(${(0.82 + 0.18 * st.k).toFixed(4)})`;
      box.style.transformOrigin = '50% 60%';
      box.style.filter = k < 1 ? `blur(${((1 - k) * 8).toFixed(2)}px)` : 'none';
      if (rule) rule.style.transform = `scaleX(${clamp01(st.k)})`;
    },
  };
}

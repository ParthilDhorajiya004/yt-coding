// hud_overlay entry: reads window.__SPEC (shot.json) + label_track.json, builds every overlay
// element on one paused GSAP timeline, and exposes the render_page.py contract.
import { Track } from './track.js';
import { safeRect } from './util.js';
import { createCallout } from './el/callout.js';
import { createArrow } from './el/arrow.js';
import { createScanRing } from './el/scan_ring.js';
import { createMeasure } from './el/measure.js';
import { createCounter } from './el/counter.js';
import { createTitle } from './el/title.js';
import { createCaption } from './el/caption.js';

const BUILDERS = {
  callout: createCallout, arrow: createArrow, scan_ring: createScanRing, measure: createMeasure,
  counter: createCounter, title: createTitle, caption: createCaption,
};

const FONT_FACES = [
  ['Montserrat', [700, 800, 900], 'AZ09'], ['Inter', [500, 600, 700], 'AZ09'],
  ['Noto Sans Gujarati', [500, 700, 800], 'સોમનાથ મંદિર ૦૧૨'],
  ['Noto Sans Devanagari', [500, 700, 800], 'रहस्य मंदिर ०१२'],
];

async function loadSpec() {
  if (window.__SPEC) return [window.__SPEC, window.__SPEC_URL || location.href];
  // standalone preview: index.html?spec=/videos/x/shots/b01/shot.json
  const url = new URLSearchParams(location.search).get('spec');
  if (!url) throw new Error('no window.__SPEC and no ?spec= param');
  const spec = await (await fetch(url)).json();
  window.__SPEC = spec; window.__SPEC_URL = url;
  return [spec, url];
}

async function loadTrack(spec, specUrl) {
  const rel = spec.params?.label_track || 'label_track.json';
  const url = new URL(rel, new URL(specUrl, location.href)).href;
  try {
    const r = await fetch(url);
    if (!r.ok) throw new Error(r.status);
    return await r.json();
  } catch (e) {
    console.warn(`[hud] label_track not loaded (${url}): ${e}; anchored overlays fall back to spec anchors`);
    return null;
  }
}

async function boot() {
  const [spec, specUrl] = await loadSpec();
  const W = spec.width || 1080, H = spec.height || 1920, fps = spec.fps || 30;
  const duration = spec.duration_sec || 5;
  const frames = Math.round(duration * fps);
  const style = Object.assign({ accent: '#FF5A36', hud: '#5FF2E6', highlight: '#FFD400', gold: '#F5C66B' }, spec.style || {});

  const stage = document.getElementById('stage');
  stage.style.width = W + 'px'; stage.style.height = H + 'px';
  const gfx = document.getElementById('gfx');
  gfx.setAttribute('width', W); gfx.setAttribute('height', H); gfx.setAttribute('viewBox', `0 0 ${W} ${H}`);
  const root = document.documentElement.style;
  root.setProperty('--hud', style.hud); root.setProperty('--accent', style.accent);
  root.setProperty('--hl', style.highlight);
  if (style.font) {
    root.setProperty('--f-caption', `"${style.font}", "Noto Sans Gujarati", "Noto Sans Devanagari", "Montserrat", sans-serif`);
  }

  // kick off every face we may use, then wait for them
  const loads = [];
  for (const [fam, weights, sample] of FONT_FACES) {
    for (const w of weights) loads.push(document.fonts.load(`${w} 40px "${fam}"`, sample).catch(() => null));
  }
  await Promise.all(loads);

  const trackData = await loadTrack(spec, specUrl);
  const track = new Track(trackData, spec, W, H);
  const tl = gsap.timeline({ paused: true });
  tl.set({}, {}, duration); // timeline spans the whole shot

  const ctx = {
    spec, style, W, H, fps, duration, frames, track, tl,
    safe: safeRect(W, H),
    svgLayer: gfx, htmlLayer: document.getElementById('html'),
  };
  const overlays = (spec.overlays || []).slice();
  const els = [];
  // draw order: graphics first, text last (captions on top)
  const order = { scan_ring: 0, measure: 1, arrow: 2, callout: 3, counter: 4, title: 5, caption: 6 };
  overlays.sort((a, b) => (order[a.type] ?? 9) - (order[b.type] ?? 9));
  // DOM creation first so the browser requests the glyph subsets actually used
  const pending = [];
  for (const ov of overlays) {
    const make = BUILDERS[ov.type];
    if (!make) { console.warn(`[hud] unknown overlay type ${ov.type}`); continue; }
    ov.start = ov.start ?? 0;
    ov.end = Math.min(ov.end ?? duration, duration);
    pending.push([ov, make]);
  }
  const built = pending.map(([ov, make]) => make(ov, ctx));
  await document.fonts.ready;
  for (const e of built) { if (e.layout) e.layout(); e.build(); els.push(e); }

  window.__frameCount = frames;
  window.__renderFrame = async (i) => {
    const t = i / fps;
    tl.seek(t, false);
    for (const e of els) e.update(i, t);
  };
  window.__hud = { spec, track, tl, els };

  // standalone preview loop (not used by the renderer)
  if (!navigator.webdriver && new URLSearchParams(location.search).has('play')) {
    let t0 = performance.now();
    const loop = () => {
      const t = ((performance.now() - t0) / 1000) % duration;
      window.__renderFrame(Math.floor(t * fps));
      requestAnimationFrame(loop);
    };
    loop();
  } else {
    await window.__renderFrame(0);
  }
}

window.__ready = boot().catch((e) => { console.error('[hud] boot failed', e); throw e; });

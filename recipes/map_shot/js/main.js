// map_shot: animated 3D map plate from shot.json (see ../README.md for params).
import * as THREE from 'three';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { ShaderPass } from 'three/addons/postprocessing/ShaderPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';
import * as G from './geo.js';
import { resolveLook } from './looks.js';
import { placeCamera, fitDistance, poseAt } from './camera.js';
import { bakeGround } from './bake.js';
import { buildHighlights } from './regions.js';
import { buildPins } from './pins.js';

const VIGNETTE = {
	uniforms: { tDiffuse: { value: null }, uAmount: { value: 0.5 }, uAspect: { value: 0.5625 } },
	vertexShader: `varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
	fragmentShader: `uniform sampler2D tDiffuse; uniform float uAmount, uAspect; varying vec2 vUv;
	void main(){ vec4 c = texture2D(tDiffuse, vUv); vec2 d = (vUv - 0.5) * vec2(uAspect, 1.0) * 1.6;
	float v = 1.0 - uAmount * smoothstep(0.25, 1.05, dot(d, d)); gl_FragColor = vec4(c.rgb * v, c.a); }`,
};

const D2R = Math.PI / 180;
const asList = (x) => (x === undefined || x === null ? [] : Array.isArray(x) ? x : [x]);

async function init() {
	const S = window.__SPEC;
	if (!S) throw new Error('map_shot: window.__SPEC missing');
	const W = S.width || 1080, H = S.height || 1920, fps = S.fps || 30;
	const N = Math.max(1, Math.round((S.duration_sec || 4) * fps));
	const P = S.params || {};
	const look = resolveLook(P);
	const camSpec = S.camera || { move: 'static' };
	const nameProp = P.name_property || null;

	// ---------- data
	const featureFCs = [];
	for (const path of asList(P.geojson)) featureFCs.push(G.toFeatureCollection(await G.loadJson(path), P.geojson_object));
	const features = featureFCs.flatMap((fc) => fc.features).filter((f) => G.featurePolygons(f).length);
	if (!features.length) throw new Error('map_shot: params.geojson has no Polygon/MultiPolygon features');
	const landFeatures = [];
	for (const b of asList(P.basemap)) {
		const path = typeof b === 'string' ? b : b.path;
		landFeatures.push(...G.toFeatureCollection(await G.loadJson(path), typeof b === 'string' ? undefined : b.object).features);
	}

	const matchAny = (f, list) => list.some((m) => G.featureMatches(f, m, nameProp));
	const focusList = asList(P.focus);
	let focusFeatures = focusList.length ? features.filter((f) => matchAny(f, focusList)) : features;
	if (focusList.length && !focusFeatures.length) {
		console.warn('map_shot: focus matched nothing, framing all features');
		focusFeatures = features;
	}
	let llb = P.focus_bbox || G.lonLatBBox(focusFeatures);
	const proj = G.makeProjection((llb[0] + llb[2]) / 2, (llb[1] + llb[3]) / 2);
	const fb0 = proj.fwd(llb[0], llb[1]), fb1 = proj.fwd(llb[2], llb[3]);
	// bbox of projected focus geometry (exact, not lon/lat corners)
	let focusBox = P.focus_bbox ? [fb0[0], fb0[1], fb1[0], fb1[1]] : null;
	const coarse = (f) => G.projectFeature(f, proj, 0, 0);
	if (!focusBox) focusBox = G.bboxOfProjected(focusFeatures.map(coarse));
	const pad = P.focus_padding ?? 0;
	const fw = focusBox[2] - focusBox[0], fh = focusBox[3] - focusBox[1];
	focusBox = [focusBox[0] - fw * pad, focusBox[1] - fh * pad, focusBox[2] + fw * pad, focusBox[3] + fh * pad];
	const focusSize = Math.max(fw, fh, 1);

	const tol = P.simplify_km ?? focusSize / 1400;
	const minArea = tol * tol * 4;
	const featPolys = features.map((f) => G.projectFeature(f, proj, tol, minArea));
	const landPolys = landFeatures.map((f) => G.projectFeature(f, proj, tol * 1.5, minArea));

	// ---------- renderer
	const renderer = new THREE.WebGLRenderer({ antialias: false, preserveDrawingBuffer: true, powerPreference: 'high-performance' });
	renderer.setPixelRatio(1);
	renderer.setSize(W, H);
	renderer.toneMapping = { aces: THREE.ACESFilmicToneMapping, neutral: THREE.NeutralToneMapping, agx: THREE.AgXToneMapping, none: THREE.NoToneMapping }[look.tone_mapping] ?? THREE.ACESFilmicToneMapping;
	renderer.toneMappingExposure = look.exposure;
	renderer.shadowMap.enabled = !!look.shadows;
	renderer.shadowMap.type = THREE.PCFSoftShadowMap;
	document.body.appendChild(renderer.domElement);

	const camera = new THREE.PerspectiveCamera(look.fov_deg, W / H, 1, 1e6);
	const reliefKm = focusSize * look.relief_km_ratio;
	const hlHeight = focusSize * look.highlight_height_ratio;
	const offsetY = P.frame_offset_y ?? 0;
	const fit = fitDistance(camera, focusBox, look.pitch_deg, look.heading_deg, look.frame_fill, reliefKm + hlHeight, offsetY);
	const base = { target: fit.target, dist: fit.dist, pitch: look.pitch_deg, heading: look.heading_deg, offsetY };
	const poseFor = (i) => poseAt(base, camSpec, N > 1 ? i / (N - 1) : 0, focusSize);

	// ---------- ground extent = union of every frame's ground footprint
	const ray = new THREE.Raycaster();
	const plane = new THREE.Plane(new THREE.Vector3(0, 0, 1), 0);
	let ex = [Infinity, Infinity, -Infinity, -Infinity];
	const grow = (x, y) => { ex = [Math.min(ex[0], x), Math.min(ex[1], y), Math.max(ex[2], x), Math.max(ex[3], y)]; };
	let maxDist = 0;
	for (let k = 0; k <= 12; k++) {
		const pose = poseFor(Math.round((k / 12) * (N - 1)));
		maxDist = Math.max(maxDist, pose.dist);
		placeCamera(camera, pose);
		for (const nx of [-1, 0, 1]) for (const ny of [-1, 0, 1]) {
			ray.setFromCamera(new THREE.Vector2(nx, ny), camera);
			const hit = new THREE.Vector3();
			const dir = ray.ray.direction;
			if (dir.z < -0.12 && ray.ray.intersectPlane(plane, hit) && hit.distanceTo(camera.position) < pose.dist * 4) grow(hit.x, hit.y);
			else { const far = ray.ray.origin.clone().addScaledVector(new THREE.Vector3(dir.x, dir.y, 0).normalize(), pose.dist * 3); grow(far.x, far.y); }
		}
	}
	const exw = ex[2] - ex[0], exh = ex[3] - ex[1];
	const extent = [ex[0] - exw * 0.08, ex[1] - exh * 0.08, ex[2] + exw * 0.08, ex[3] + exh * 0.08];

	// texture px per on-screen px (so draped border widths are in screen pixels)
	const visibleWidthKm = 2 * base.dist * Math.tan((look.fov_deg * D2R) / 2) * (W / H);
	const texSize = Math.min(P.texture_size ?? 4096, renderer.capabilities.maxTextureSize);
	const texPxPerKm = texSize / Math.max(extent[2] - extent[0], extent[3] - extent[1]);
	const texPxPerScreenPx = (texPxPerKm * visibleWidthKm) / W;

	const ground = bakeGround(renderer, { extent, texSize, landPolys, featurePolys: featPolys, look, focusSize, reliefKm, texPxPerScreenPx, seed: P.seed ?? 0 });

	// ---------- scene
	const scene = new THREE.Scene();
	scene.background = new THREE.Color(look.background);
	scene.fog = new THREE.Fog(look.background, maxDist * 1.6, maxDist * 4.5);
	const gw = extent[2] - extent[0], gh = extent[3] - extent[1];
	const segs = P.ground_segments ?? 512;
	const ggeo = new THREE.PlaneGeometry(gw, gh, gw >= gh ? segs : Math.round((segs * gw) / gh), gw >= gh ? Math.round((segs * gh) / gw) : segs);
	const gmat = new THREE.MeshStandardMaterial({
		map: ground.albedo, normalMap: ground.normal, displacementMap: ground.height, displacementScale: reliefKm,
		roughness: look.name === 'clay_white' ? 0.96 : 0.88, metalness: 0,
	});
	if (ground.emissive) { gmat.emissiveMap = ground.emissive; gmat.emissive = new THREE.Color(1, 1, 1); gmat.emissiveIntensity = 1.7 * look.border_glow; }
	const gmesh = new THREE.Mesh(ggeo, gmat);
	gmesh.position.set((extent[0] + extent[2]) / 2, (extent[1] + extent[3]) / 2, 0);
	gmesh.receiveShadow = true; gmesh.castShadow = !!look.shadows;
	scene.add(gmesh);

	const sunDir = new THREE.Vector3(Math.sin(look.sun_azimuth_deg * D2R) * Math.cos(look.sun_elevation_deg * D2R),
		Math.cos(look.sun_azimuth_deg * D2R) * Math.cos(look.sun_elevation_deg * D2R), Math.sin(look.sun_elevation_deg * D2R));
	const sun = new THREE.DirectionalLight(look.name === 'clay_white' ? 0xfff6ea : 0xfff0dc, look.name === 'clay_white' ? 2.3 : 2.6);
	sun.position.copy(base.target).addScaledVector(sunDir, maxDist * 2);
	sun.target.position.copy(base.target);
	scene.add(sun, sun.target);
	if (look.shadows) {
		sun.castShadow = true;
		const half = Math.max(gw, gh) * 0.5;
		Object.assign(sun.shadow.camera, { left: -half, right: half, top: half, bottom: -half, near: maxDist * 0.5, far: maxDist * 4 });
		sun.shadow.camera.updateProjectionMatrix();
		sun.shadow.mapSize.set(4096, 4096);
		sun.shadow.radius = 6; sun.shadow.blurSamples = 16;
		sun.shadow.bias = -0.0004; sun.shadow.normalBias = reliefKm * 0.05;
	}
	if (look.name === 'clay_white') scene.add(new THREE.HemisphereLight(0xf4f8ff, 0xb8afa3, 1.35));
	else scene.add(new THREE.HemisphereLight(0x9fb2d8, 0x2a2018, 0.9));

	// highlights
	const resolution = new THREE.Vector2(W, H);
	const hlItems = [];
	asList(P.highlight).forEach((h, idx) => {
		const m = typeof h === 'string' ? h : h.where ? { where: h.where } : (h.match ?? h.name);
		const sel = features.map((f, i) => (G.featureMatches(f, m, nameProp) ? featPolys[i] : null)).filter(Boolean).flat();
		if (!sel.length) { console.warn('map_shot: highlight matched nothing:', JSON.stringify(m)); return; }
		const o = typeof h === 'object' ? h : {};
		const color = o.color || look.highlight_color;
		hlItems.push({
			polys: sel, color,
			outline: o.outline_color || '#' + new THREE.Color(color).lerp(new THREE.Color('#ffffff'), 0.15).getHexString(),
			start: o.start ?? idx * 0.8, duration: o.duration ?? 0.9, end: o.end, fade_out: o.fade_out ?? 0.5,
			height: (o.height_ratio ?? look.highlight_height_ratio) * focusSize + (look.name === 'clay_white' ? reliefKm : 0),
			brightness: o.brightness ?? (look.name === 'clay_white' ? 1.0 : 0.8),
		});
	});
	const highlights = buildHighlights(scene, hlItems, { look, extent, albedo: ground.albedo, normal: ground.normal, resolution });

	// surface height (terrain or top of a raised region) at time t
	const hCache = new Map();
	const groundZ = (x, y) => {
		const key = x.toFixed(3) + ',' + y.toFixed(3);
		if (!hCache.has(key)) hCache.set(key, ground.heightAt(x, y) * reliefKm);
		return hCache.get(key);
	};
	const surfaceZ = (x, y, t) => Math.max(groundZ(x, y), highlights.topAt(x, y, t));

	// pins
	const anchors = (S.anchors || []).filter((a) => Array.isArray(a.geo));
	const anchorById = Object.fromEntries(anchors.map((a) => [a.id, a]));
	const pinList = asList(P.pins).map((p, i) => {
		const geo = p.geo || (p.anchor && anchorById[p.anchor] && anchorById[p.anchor].geo);
		if (!geo) { console.warn('map_shot: pin without geo/anchor', JSON.stringify(p)); return null; }
		return { ...p, xy: proj.fwd(geo[0], geo[1]), start: p.start ?? 0.3 + i * 0.25 };
	}).filter(Boolean);
	const pins = buildPins(scene, pinList, { look, unitKm: focusSize * 0.055 * (P.pin_scale ?? 1) });

	// post
	const rt = new THREE.WebGLRenderTarget(W, H, { type: THREE.HalfFloatType, samples: P.msaa ?? 4 });
	const composer = new EffectComposer(renderer, rt);
	composer.setPixelRatio(1);
	composer.setSize(W, H);
	composer.addPass(new RenderPass(scene, camera));
	if (look.bloom_strength > 0) composer.addPass(new UnrealBloomPass(new THREE.Vector2(W, H), look.bloom_strength, look.bloom_radius, look.bloom_threshold));
	if (look.vignette > 0) {
		const v = new ShaderPass(VIGNETTE);
		v.uniforms.uAmount.value = look.vignette; v.uniforms.uAspect.value = W / H;
		composer.addPass(v);
	}
	composer.addPass(new OutputPass());

	// ---------- frame API
	const track = Object.fromEntries(anchors.map((a) => [a.id, new Array(N).fill(null)]));
	const anchorXY = anchors.map((a) => ({ id: a.id, xy: proj.fwd(a.geo[0], a.geo[1]) }));
	const v = new THREE.Vector3(), vc = new THREE.Vector3();

	window.__frameCount = N;
	window.__renderFrame = async (i) => {
		const t = i / fps;
		const pose = poseFor(i);
		placeCamera(camera, pose);
		highlights.update(t);
		pins.update(t, surfaceZ, pose.heading);
		composer.render();
		for (const a of anchorXY) {
			const z = surfaceZ(a.xy[0], a.xy[1], t);
			v.set(a.xy[0], a.xy[1], z);
			vc.copy(v).applyMatrix4(camera.matrixWorldInverse);
			v.project(camera);
			const px = ((v.x + 1) / 2) * W, py = ((1 - v.y) / 2) * H;
			const vis = vc.z < 0 && v.z > -1 && v.z < 1 && px >= 0 && px <= W && py >= 0 && py <= H ? 1 : 0;
			track[a.id][i] = [Math.round(px * 10) / 10, Math.round(py * 10) / 10, vis];
		}
		const gl = renderer.getContext();
		gl.finish();
	};
	window.__labelTrack = () => ({
		fps, width: W, height: H, frames: N,
		anchors: Object.fromEntries(Object.entries(track).map(([k, arr]) => [k, arr.map((x) => x || [0, 0, 0])])),
	});
	window.__mapDebug = { extent, focusBox, focusSize, base, reliefKm, tex: [ground.W, ground.H] };
}

window.__ready = init().catch((e) => { console.error('map_shot init failed:', e && e.stack ? e.stack : e); throw e; });

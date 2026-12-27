// Animated location pins. style "beacon" (glowing pin + light beam + pulse rings)
// or "pin" (glossy map pin with soft shadow + one pulse ring).
import * as THREE from 'three';
import { ease, clamp01 } from './camera.js';

function teardrop(size) {
	// profile in (r, y) for LatheGeometry; tip at origin, head centre at c, head radius a
	const a = size * 0.42, c = size * 1.25;
	const th = Math.asin(a / c), L = Math.sqrt(c * c - a * a);
	const pts = [new THREE.Vector2(0, 0)];
	for (let i = 1; i <= 6; i++) { const s = (i / 6) * L; pts.push(new THREE.Vector2(s * Math.sin(th), s * Math.cos(th))); }
	// arc from tangent point (angle from +y axis = PI - (PI/2 - th)) up to the top
	const start = Math.PI / 2 + th; // angle measured from +y axis around head centre
	for (let i = 1; i <= 20; i++) {
		const ang = start * (1 - i / 20);
		pts.push(new THREE.Vector2(a * Math.sin(ang), c + a * Math.cos(ang)));
	}
	pts[pts.length - 1].x = 0;
	const g = new THREE.LatheGeometry(pts, 40);
	g.rotateX(Math.PI / 2); // y-up profile -> z-up
	return { geo: g, headZ: c, headR: a };
}

const BEAM_FRAG = /* glsl */ `
uniform vec3 uColor; uniform float uOpacity; varying vec2 vUv;
void main(){ float a = pow(1.0 - vUv.y, 2.2) * uOpacity; gl_FragColor = vec4(uColor * a, a); }`;
const BEAM_VERT = /* glsl */ `varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`;
const RING_FRAG = /* glsl */ `
uniform vec3 uColor; uniform float uOpacity, uPremul; varying vec2 vUv;
void main(){ vec2 d = vUv - 0.5; float r = length(d) * 2.0;
  float a = smoothstep(0.78, 0.92, r) * (1.0 - smoothstep(0.92, 1.0, r)) * uOpacity;
  a += (1.0 - smoothstep(0.0, 0.9, r)) * 0.18 * uOpacity;
  gl_FragColor = vec4(uPremul > 0.5 ? uColor * a : uColor, a); }`;

export function buildPins(scene, pins, ctx) {
	const { look, unitKm } = ctx;
	const beacon = (look.pin_style || 'beacon') === 'beacon';
	const built = pins.map((p) => {
		const size = unitKm * (p.size ?? 1);
		const color = new THREE.Color(p.color || look.pin_color);
		const style = p.style || look.pin_style;
		const root = new THREE.Group();
		const { geo, headZ, headR } = teardrop(size);
		const body = new THREE.Group();
		let pinMat;
		if (style === 'beacon') {
			pinMat = new THREE.MeshBasicMaterial({ color: color.clone().multiplyScalar(1.6), transparent: true });
		} else {
			pinMat = new THREE.MeshPhysicalMaterial({ color, roughness: 0.28, metalness: 0.0, clearcoat: 1, clearcoatRoughness: 0.15, transparent: true });
		}
		const pin = new THREE.Mesh(geo, pinMat);
		pin.castShadow = style !== 'beacon';
		body.add(pin);
		const dot = new THREE.Mesh(new THREE.SphereGeometry(headR * 0.42, 24, 16),
			style === 'beacon' ? new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true }) : new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.4, transparent: true }));
		dot.position.set(0, -headR * 0.62, headZ + headR * 0.1); // facing the camera (south side), slightly forward
		dot.scale.set(1, 0.55, 1);
		body.add(dot);
		root.add(body);

		const rings = [];
		const nRings = style === 'beacon' ? 3 : 1;
		for (let i = 0; i < nRings; i++) {
			const m = new THREE.ShaderMaterial({ vertexShader: BEAM_VERT, fragmentShader: RING_FRAG, transparent: true, depthWrite: false,
				blending: style === 'beacon' ? THREE.AdditiveBlending : THREE.NormalBlending,
				uniforms: { uColor: { value: color.clone().multiplyScalar(style === 'beacon' ? 1.5 : 1.0) }, uOpacity: { value: 0 }, uPremul: { value: style === 'beacon' ? 1 : 0 } } });
			const r = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), m);
			r.position.z = size * 0.02;
			r.renderOrder = 4;
			root.add(r); rings.push(r);
		}
		let beam = null;
		if (style === 'beacon' && p.beam !== false) {
			const bg = new THREE.CylinderGeometry(size * 0.12, size * 0.12, size * 7, 24, 1, true);
			bg.rotateX(Math.PI / 2); bg.translate(0, 0, size * 3.5);
			// cylinder uv.y runs bottom->top after rotation? ensure 0 at ground
			const uv = bg.attributes.uv, pos = bg.attributes.position;
			for (let i = 0; i < uv.count; i++) uv.setY(i, pos.getZ(i) / (size * 7));
			beam = new THREE.Mesh(bg, new THREE.ShaderMaterial({ vertexShader: BEAM_VERT, fragmentShader: BEAM_FRAG, transparent: true, depthWrite: false,
				blending: THREE.AdditiveBlending, side: THREE.DoubleSide, uniforms: { uColor: { value: color.clone().multiplyScalar(1.4) }, uOpacity: { value: 0 } } }));
			beam.renderOrder = 5;
			root.add(beam);
		}
		root.visible = false;
		scene.add(root);
		return { p, root, body, rings, beam, size, mats: [pinMat, dot.material], style };
	});

	return {
		update(t, surfaceZ, headingDeg = 0) {
			for (const b of built) {
				const st = b.p.start ?? 0;
				const k = (t - st) / 0.55;
				if (k <= 0) { b.root.visible = false; continue; }
				b.root.visible = true;
				const [x, y] = b.p.xy;
				b.root.position.set(x, y, surfaceZ(x, y, t));
				const kk = clamp01(k);
				const drop = 1 - ease('outBack')(kk);
				b.body.position.z = drop * b.size * 3.2;
				b.body.rotation.z = (-headingDeg * Math.PI) / 180; // keep the white dot facing the camera
				const sc = 0.35 + 0.65 * ease('outCubic')(clamp01(kk * 1.5));
				b.body.scale.setScalar(sc);
				for (const m of b.mats) m.opacity = clamp01(kk * 3);
				const period = 1.6;
				b.rings.forEach((r, i) => {
					const ph = ((t - st - 0.35) / period + i / b.rings.length);
					if (t - st < 0.35 + (i / b.rings.length) * period) { r.material.uniforms.uOpacity.value = 0; return; }
					const f = ph - Math.floor(ph);
					const rad = b.size * (0.4 + (b.style === 'beacon' ? 2.6 : 1.8) * ease('outCubic')(f));
					r.scale.set(rad, rad, 1);
					r.material.uniforms.uOpacity.value = (1 - f) * (b.style === 'beacon' ? 0.9 : 0.55);
				});
				if (b.beam) b.beam.material.uniforms.uOpacity.value = 0.55 * ease('outCubic')(clamp01((t - st - 0.25) / 0.6));
			}
		},
	};
}

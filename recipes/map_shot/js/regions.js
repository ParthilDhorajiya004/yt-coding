// Highlighted regions: extruded slabs that rise + fade in, with neon outline (glow look)
// or matte clay material (clay look).
import * as THREE from 'three';
import { Line2 } from 'three/addons/lines/Line2.js';
import { LineGeometry } from 'three/addons/lines/LineGeometry.js';
import { LineMaterial } from 'three/addons/lines/LineMaterial.js';
import { ease, clamp01 } from './camera.js';
import { pointInPolys } from './geo.js';

const GLOW_VERT = /* glsl */ `
varying vec2 vUv; varying float vZ;
void main(){ vUv = uv; vZ = position.z; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`;
const GLOW_FRAG = /* glsl */ `
uniform sampler2D tMap; uniform vec3 uColor; uniform float uTex, uOpacity, uSide, uBright;
varying vec2 vUv; varying float vZ;
void main(){
  vec3 a = texture2D(tMap, vUv).rgb;
  float lum = dot(a, vec3(0.299, 0.587, 0.114));
  float d = smoothstep(0.004, 0.16, lum);
  vec3 c = uColor * mix(1.0, 0.45 + 1.0 * d, uTex) * uBright;
  if (uSide > 0.5) c = uColor * (0.18 + 0.32 * vZ);
  gl_FragColor = vec4(c, uOpacity);
}`;

function shapesFromPolys(polys) {
	return polys.map((p) => {
		const s = new THREE.Shape(p.outer.map((q) => new THREE.Vector2(q[0], q[1])));
		s.holes = p.holes.map((h) => new THREE.Path(h.map((q) => new THREE.Vector2(q[0], q[1]))));
		return s;
	});
}

export function buildHighlights(scene, items, ctx) {
	const { look, extent, albedo, resolution } = ctx; // ctx.normal: ground normal map (clay top relief)
	const [ex0, ey0, ex1, ey1] = extent;
	const glow = look.name !== 'clay_white';
	const built = [];
	for (const it of items) {
		const geo = new THREE.ExtrudeGeometry(shapesFromPolys(it.polys), { depth: 1, bevelEnabled: false, curveSegments: 1 });
		// ground-aligned UVs so the slab top shows the same terrain as the ground under it
		const pos = geo.attributes.position, uv = geo.attributes.uv;
		for (let i = 0; i < pos.count; i++) uv.setXY(i, (pos.getX(i) - ex0) / (ex1 - ex0), (pos.getY(i) - ey0) / (ey1 - ey0));
		uv.needsUpdate = true;
		geo.computeVertexNormals();
		const color = new THREE.Color(it.color);
		let mats;
		if (glow) {
			const mk = (side) => new THREE.ShaderMaterial({
				vertexShader: GLOW_VERT, fragmentShader: GLOW_FRAG, transparent: true, depthWrite: true,
				uniforms: { tMap: { value: albedo }, uColor: { value: color.clone() }, uTex: { value: look.highlight_texture },
					uOpacity: { value: 0 }, uSide: { value: side }, uBright: { value: it.brightness } },
			});
			mats = [mk(0), mk(1)];
		} else {
			mats = [
				new THREE.MeshStandardMaterial({ color, map: albedo, normalMap: ctx.normal || null, roughness: 0.92, metalness: 0, transparent: true, opacity: 0 }),
				new THREE.MeshStandardMaterial({ color: color.clone().multiplyScalar(0.93), roughness: 0.95, metalness: 0, transparent: true, opacity: 0 }),
			];
		}
		const mesh = new THREE.Mesh(geo, mats);
		mesh.castShadow = !glow; mesh.receiveShadow = !glow;
		mesh.renderOrder = 2;
		mesh.visible = false;
		scene.add(mesh);

		const lines = [];
		if (glow && look.outline_width_px > 0) {
			const oc = new THREE.Color(it.outline);
			for (const p of it.polys) for (const ring of [p.outer, ...p.holes]) {
				const arr = [];
				for (const q of [...ring, ring[0]]) arr.push(q[0], q[1], 0);
				for (const [w, op, bright] of [[look.outline_width_px * 2.4, 0.22, 1.0], [look.outline_width_px, 1.0, 1.25]]) {
					const g = new LineGeometry(); g.setPositions(arr);
					const m = new LineMaterial({ color: oc.clone().multiplyScalar(bright), linewidth: w, transparent: true, opacity: 0, depthWrite: false, worldUnits: false });
					m.resolution.copy(resolution);
					m.userData.maxOpacity = op;
					const l = new Line2(g, m);
					l.computeLineDistances();
					l.renderOrder = 3; l.visible = false;
					scene.add(l); lines.push(l);
				}
			}
		}
		built.push({ it, mesh, mats, lines });
	}

	const state = (b, t) => {
		const { start, duration, end, fade_out } = b.it;
		if (t < start) return { h: 0, a: 0 };
		const k = clamp01((t - start) / duration);
		let h = ease('outCubic')(k), a = ease('outQuad')(clamp01(k * 1.6));
		if (end !== undefined && end !== null && t > end) {
			const o = clamp01((t - end) / fade_out);
			h *= 1 - ease('inOutSine')(o); a *= 1 - o;
		}
		return { h, a };
	};

	return {
		update(t) {
			for (const b of built) {
				const { h, a } = state(b, t);
				const z = Math.max(0.0005, h) * b.it.height;
				b.mesh.visible = a > 0.001;
				b.mesh.scale.z = z;
				for (const m of b.mats) { if (m.uniforms) m.uniforms.uOpacity.value = a; else m.opacity = a; }
				for (const l of b.lines) {
					l.visible = a > 0.001;
					l.position.z = z + b.it.height * 0.01;
					l.material.opacity = a * l.material.userData.maxOpacity;
				}
			}
		},
		topAt(x, y, t) {
			let top = -Infinity;
			for (const b of built) {
				const { h, a } = state(b, t);
				if (a > 0.001 && pointInPolys(x, y, b.it.polys)) top = Math.max(top, Math.max(0.0005, h) * b.it.height);
			}
			return top;
		},
	};
}

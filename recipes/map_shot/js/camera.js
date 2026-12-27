import * as THREE from 'three';

const PI = Math.PI;
export const EASES = {
	linear: (t) => t,
	inSine: (t) => 1 - Math.cos((t * PI) / 2),
	outSine: (t) => Math.sin((t * PI) / 2),
	inOutSine: (t) => -(Math.cos(PI * t) - 1) / 2,
	inQuad: (t) => t * t,
	outQuad: (t) => 1 - (1 - t) * (1 - t),
	inOutQuad: (t) => (t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2),
	inCubic: (t) => t * t * t,
	outCubic: (t) => 1 - Math.pow(1 - t, 3),
	inOutCubic: (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2),
	outQuart: (t) => 1 - Math.pow(1 - t, 4),
	inOutQuart: (t) => (t < 0.5 ? 8 * t ** 4 : 1 - Math.pow(-2 * t + 2, 4) / 2),
	outExpo: (t) => (t === 1 ? 1 : 1 - Math.pow(2, -10 * t)),
	inOutExpo: (t) => (t === 0 ? 0 : t === 1 ? 1 : t < 0.5 ? Math.pow(2, 20 * t - 10) / 2 : (2 - Math.pow(2, -20 * t + 10)) / 2),
	outBack: (t) => { const c1 = 1.70158, c3 = c1 + 1; return 1 + c3 * Math.pow(t - 1, 3) + c1 * Math.pow(t - 1, 2); },
};
export const ease = (name) => EASES[name] || EASES.inOutSine;
export const clamp01 = (x) => Math.max(0, Math.min(1, x));
const D2R = PI / 180;

export function placeCamera(cam, pose) {
	const p = Math.min(pose.pitch, 89.5) * D2R, h = pose.heading * D2R;
	const off = new THREE.Vector3(-Math.sin(h) * Math.cos(p), -Math.cos(h) * Math.cos(p), Math.sin(p)).multiplyScalar(pose.dist);
	cam.position.copy(pose.target).add(off);
	cam.up.set(0, 0, 1);
	cam.lookAt(pose.target);
	cam.near = pose.dist * 0.02;
	cam.far = pose.dist * 12;
	cam.updateProjectionMatrix();
	if (pose.offsetY) {
		// lens shift: moves the target up (+) / down (-) on screen in NDC units
		cam.projectionMatrix.elements[9] = -pose.offsetY;
		cam.projectionMatrixInverse.copy(cam.projectionMatrix).invert();
	}
	cam.updateMatrixWorld(true);
}

// Find the distance at which the bbox (z = 0..topZ) fills `fill` of the frame (NDC).
export function fitDistance(cam, bbox, pitch, heading, fill, topZ, offsetY) {
	const [x0, y0, x1, y1] = bbox;
	const target = new THREE.Vector3((x0 + x1) / 2, (y0 + y1) / 2, 0);
	const pts = [];
	for (const z of [0, topZ]) for (const x of [x0, x1]) for (const y of [y0, y1]) pts.push(new THREE.Vector3(x, y, z));
	// a few mid-edge points help with tilted views
	pts.push(new THREE.Vector3((x0 + x1) / 2, y0, 0), new THREE.Vector3((x0 + x1) / 2, y1, 0), new THREE.Vector3(x0, (y0 + y1) / 2, 0), new THREE.Vector3(x1, (y0 + y1) / 2, 0));
	const size = Math.max(x1 - x0, y1 - y0, 1);
	let lo = size * 0.05, hi = size * 50;
	const v = new THREE.Vector3();
	for (let it = 0; it < 50; it++) {
		const mid = (lo + hi) / 2;
		placeCamera(cam, { target, pitch, heading, dist: mid, offsetY });
		let ok = true;
		for (const p of pts) {
			v.copy(p).project(cam);
			if (Math.abs(v.x) > fill || Math.abs(v.y - offsetY) > fill || v.z > 1) { ok = false; break; }
		}
		if (ok) hi = mid; else lo = mid;
	}
	return { target, dist: hi };
}

// Camera pose at normalised time t (0..1) for a shot.camera block.
export function poseAt(base, camSpec, t, focusSize) {
	const s = camSpec.strength ?? 0.6;
	const p = ease(camSpec.ease || 'inOutSine')(clamp01(t));
	const pose = { target: base.target.clone(), pitch: base.pitch, heading: base.heading, dist: base.dist, offsetY: base.offsetY || 0 };
	switch (camSpec.move || 'static') {
		case 'push_in':
			pose.dist = base.dist * THREE.MathUtils.lerp(1 + 0.6 * s, 1, p);
			break;
		case 'pull_out':
			pose.dist = base.dist * THREE.MathUtils.lerp(1, 1 + 0.6 * s, p);
			break;
		case 'orbit_left':
		case 'orbit_right': {
			const dir = camSpec.move === 'orbit_left' ? -1 : 1;
			pose.heading = base.heading + dir * (p - 0.5) * 70 * s;
			break;
		}
		case 'crane_up':
		case 'crane_down': {
			const q = camSpec.move === 'crane_up' ? p : 1 - p;
			pose.pitch = Math.min(88, THREE.MathUtils.lerp(base.pitch - 18 * s, base.pitch + 10 * s, q));
			pose.dist = base.dist * THREE.MathUtils.lerp(1, 1 + 0.25 * s, q);
			break;
		}
		case 'pan_left':
		case 'pan_right': {
			const dir = camSpec.move === 'pan_right' ? 1 : -1;
			const h = base.heading * D2R;
			const right = new THREE.Vector3(Math.cos(h), -Math.sin(h), 0);
			pose.target.addScaledVector(right, dir * (p - 0.5) * 0.36 * s * focusSize);
			break;
		}
		default:
			break;
	}
	return pose;
}

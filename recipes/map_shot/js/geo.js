// Geo helpers: loading (GeoJSON + TopoJSON), local projection, simplification,
// feature matching and point-in-polygon. Pure JS, no three.js dependency.

const R_KM = 6371.0088;
const D2R = Math.PI / 180;

export function resolveUrl(rel) {
	const base = location.origin + (window.__SPEC_URL || '/');
	return new URL(rel, base).href;
}

export async function loadJson(rel) {
	const url = resolveUrl(rel);
	const res = await fetch(url);
	if (!res.ok) throw new Error(`map_shot: cannot load ${rel} (${res.status} ${url})`);
	return res.json();
}

// ---- TopoJSON -> GeoJSON (only what we need: Polygon / MultiPolygon / collections)
function topoArcs(topo) {
	const t = topo.transform;
	return topo.arcs.map((arc) => {
		if (!t) return arc.map((p) => [p[0], p[1]]);
		let x = 0, y = 0;
		return arc.map((p) => {
			x += p[0]; y += p[1];
			return [x * t.scale[0] + t.translate[0], y * t.scale[1] + t.translate[1]];
		});
	});
}

function topoRing(arcs, idx) {
	const out = [];
	for (const i of idx) {
		const a = i < 0 ? arcs[~i].slice().reverse() : arcs[i];
		for (let k = out.length ? 1 : 0; k < a.length; k++) out.push(a[k]);
	}
	return out;
}

function topoGeom(arcs, g) {
	if (g.type === 'GeometryCollection') return g.geometries.flatMap((x) => topoGeom(arcs, x));
	const props = g.properties || {};
	if (g.id !== undefined && props.id === undefined) props.id = g.id;
	if (g.type === 'Polygon') {
		return [{ type: 'Feature', properties: props, geometry: { type: 'Polygon', coordinates: g.arcs.map((r) => topoRing(arcs, r)) } }];
	}
	if (g.type === 'MultiPolygon') {
		return [{ type: 'Feature', properties: props, geometry: { type: 'MultiPolygon', coordinates: g.arcs.map((p) => p.map((r) => topoRing(arcs, r))) } }];
	}
	return [];
}

export function toFeatureCollection(data, objectName) {
	if (data.type === 'Topology') {
		const names = Object.keys(data.objects);
		const name = objectName && data.objects[objectName] ? objectName : (data.objects.land ? 'land' : names[0]);
		const arcs = topoArcs(data);
		return { type: 'FeatureCollection', features: topoGeom(arcs, data.objects[name]) };
	}
	if (data.type === 'FeatureCollection') return data;
	if (data.type === 'Feature') return { type: 'FeatureCollection', features: [data] };
	if (data.type === 'Polygon' || data.type === 'MultiPolygon') {
		return { type: 'FeatureCollection', features: [{ type: 'Feature', properties: {}, geometry: data }] };
	}
	throw new Error('map_shot: unsupported geo data type ' + data.type);
}

// List of polygons, each polygon = [outerRing, ...holes], ring = [[lon,lat],...]
export function featurePolygons(f) {
	const g = f.geometry;
	if (!g) return [];
	if (g.type === 'Polygon') return [g.coordinates];
	if (g.type === 'MultiPolygon') return g.coordinates;
	return [];
}

// ---- projection: equirectangular scaled by cos(lat0), units = km
export function makeProjection(lon0, lat0) {
	const k = Math.cos(lat0 * D2R);
	return {
		lon0, lat0,
		fwd: (lon, lat) => [R_KM * (lon - lon0) * D2R * k, R_KM * (lat - lat0) * D2R],
		inv: (x, y) => [lon0 + x / (R_KM * D2R * k), lat0 + y / (R_KM * D2R)],
	};
}

export function lonLatBBox(features) {
	let a = Infinity, b = Infinity, c = -Infinity, d = -Infinity;
	for (const f of features) for (const poly of featurePolygons(f)) for (const p of poly[0]) {
		if (p[0] < a) a = p[0]; if (p[0] > c) c = p[0];
		if (p[1] < b) b = p[1]; if (p[1] > d) d = p[1];
	}
	return [a, b, c, d];
}

// ---- Douglas-Peucker (iterative) on projected rings
function simplifyRing(pts, tol) {
	const n = pts.length;
	if (n <= 4 || tol <= 0) return pts;
	const keep = new Uint8Array(n);
	keep[0] = keep[n - 1] = 1;
	const stack = [[0, n - 1]];
	const t2 = tol * tol;
	while (stack.length) {
		const [s, e] = stack.pop();
		const ax = pts[s][0], ay = pts[s][1], bx = pts[e][0], by = pts[e][1];
		const dx = bx - ax, dy = by - ay, L = dx * dx + dy * dy;
		let best = -1, bi = -1;
		for (let i = s + 1; i < e; i++) {
			const px = pts[i][0] - ax, py = pts[i][1] - ay;
			let d;
			if (L === 0) d = px * px + py * py;
			else {
				const c = (px * dx + py * dy);
				d = px * px + py * py - (c * c) / L;
			}
			if (d > best) { best = d; bi = i; }
		}
		if (best > t2 && bi > 0) {
			keep[bi] = 1;
			stack.push([s, bi], [bi, e]);
		}
	}
	const out = [];
	for (let i = 0; i < n; i++) if (keep[i]) out.push(pts[i]);
	return out;
}

export function ringArea(r) {
	let a = 0;
	for (let i = 0, j = r.length - 1; i < r.length; j = i++) a += (r[j][0] - r[i][0]) * (r[j][1] + r[i][1]);
	return a / 2; // >0 = clockwise in y-up? (sign only used relatively)
}

// Project + simplify a feature into [{outer:[[x,y]..], holes:[[..]..]}], dropping specks.
export function projectFeature(f, proj, tolKm, minAreaKm2) {
	const out = [];
	for (const poly of featurePolygons(f)) {
		const rings = poly.map((ring) => {
			let r = ring.map((p) => proj.fwd(p[0], p[1]));
			if (r.length > 1) {
				const a = r[0], b = r[r.length - 1];
				if (a[0] === b[0] && a[1] === b[1]) r = r.slice(0, -1);
			}
			return simplifyRing(r, tolKm);
		});
		const outer = rings[0];
		if (!outer || outer.length < 3 || Math.abs(ringArea(outer)) < minAreaKm2) continue;
		const holes = rings.slice(1).filter((h) => h.length >= 3 && Math.abs(ringArea(h)) >= minAreaKm2);
		out.push({ outer, holes });
	}
	return out;
}

export function bboxOfProjected(list) {
	let a = Infinity, b = Infinity, c = -Infinity, d = -Infinity;
	for (const polys of list) for (const p of polys) for (const q of p.outer) {
		if (q[0] < a) a = q[0]; if (q[0] > c) c = q[0];
		if (q[1] < b) b = q[1]; if (q[1] > d) d = q[1];
	}
	return [a, b, c, d];
}

// ---- matching: "Gujarat" (any string property, case-insensitive) or {"NAME_1": "Gujarat"}
export function featureMatches(f, m, nameProp) {
	const props = f.properties || {};
	if (m === null || m === undefined) return false;
	if (typeof m === 'string' || typeof m === 'number') {
		const s = String(m).toLowerCase();
		if (nameProp) return String(props[nameProp] ?? '').toLowerCase() === s;
		return Object.values(props).some((v) => (typeof v === 'string' || typeof v === 'number') && String(v).toLowerCase() === s);
	}
	if (typeof m === 'object') {
		const where = m.where || m;
		return Object.entries(where).every(([k, v]) => {
			const pv = props[k];
			if (Array.isArray(v)) return v.map((x) => String(x).toLowerCase()).includes(String(pv).toLowerCase());
			return String(pv).toLowerCase() === String(v).toLowerCase();
		});
	}
	return false;
}

export function featureName(f, nameProp) {
	const p = f.properties || {};
	if (nameProp && p[nameProp] !== undefined) return String(p[nameProp]);
	for (const k of ['name', 'NAME', 'NAME_2', 'NAME_1', 'district', 'DISTRICT', 'st_nm', 'NAME_0']) if (p[k] !== undefined) return String(p[k]);
	return '';
}

function inRing(x, y, r) {
	let inside = false;
	for (let i = 0, j = r.length - 1; i < r.length; j = i++) {
		const xi = r[i][0], yi = r[i][1], xj = r[j][0], yj = r[j][1];
		if ((yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside;
	}
	return inside;
}

export function pointInPolys(x, y, polys) {
	for (const p of polys) {
		if (inRing(x, y, p.outer) && !p.holes.some((h) => inRing(x, y, h))) return true;
	}
	return false;
}

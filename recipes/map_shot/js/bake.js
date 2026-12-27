// Ground bake: 2D canvases (land mask, blurred masks, draped decor) -> GPU shader that
// writes albedo, height and normal render targets once. The ground mesh then uses them
// as map / displacementMap / normalMap, so per-frame cost is just a textured mesh.
import * as THREE from 'three';

const NOISE = /* glsl */ `
float hash12(vec2 p){ vec3 p3 = fract(vec3(p.xyx) * .1031); p3 += dot(p3, p3.yzx + 33.33); return fract((p3.x + p3.y) * p3.z); }
float vnoise(vec2 p){ vec2 i = floor(p), f = fract(p); vec2 u = f*f*(3.0-2.0*f);
  return mix(mix(hash12(i), hash12(i+vec2(1,0)), u.x), mix(hash12(i+vec2(0,1)), hash12(i+vec2(1,1)), u.x), u.y); }
const mat2 ROT = mat2(0.80, 0.60, -0.60, 0.80);
float fbm(vec2 p){ float a = 0.5, s = 0.0; for(int i=0;i<6;i++){ s += a*vnoise(p); p = ROT*p*2.03 + 17.1; a *= 0.5; } return s / 0.984; }
float fbm3(vec2 p){ float a = 0.5, s = 0.0; for(int i=0;i<3;i++){ s += a*vnoise(p); p = ROT*p*2.03 + 17.1; a *= 0.5; } return s / 0.875; }
float ridged(vec2 p){ float a = 0.5, s = 0.0; for(int i=0;i<5;i++){ float n = 1.0 - abs(2.0*vnoise(p) - 1.0); s += a*n*n; p = ROT*p*2.11 + 3.7; a *= 0.5; } return s / 0.97; }
`;

const VERT = /* glsl */ `varying vec2 vUv; void main(){ vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }`;

const FRAG = /* glsl */ `
precision highp float;
varying vec2 vUv;
uniform sampler2D tMask, tBlurS, tBlurL, tDecor, tHeight;
uniform int uMode, uLook;
uniform vec2 uKm, uTexel;
uniform float uFreq, uRelief, uSeed;
uniform vec3 cLandLow, cLandHigh, cSeaDeep, cSeaShallow;
${NOISE}
vec3 toLin(vec3 c){ return pow(c, vec3(2.2)); }

// shared terrain fields (glow look): t = tone, v = vein ridges, w = warp
void fields(vec2 p, out float t, out float v, out float g){
  vec2 w = vec2(fbm3(p*0.7), fbm3(p*0.7 + vec2(5.2, 1.3)));
  t = fbm(p*1.3 + 1.8*w);
  v = ridged(p*2.1 + 1.4*w);
  g = fbm3(p*11.0);
}

void main(){
  vec2 p = vUv * uKm * uFreq + uSeed;
  float m = texture2D(tMask, vUv).r;
  float bs = texture2D(tBlurS, vUv).r;
  float bl = texture2D(tBlurL, vUv).r;
  float land = smoothstep(0.42, 0.58, m);

  if (uMode == 2) {
    float hL = texture2D(tHeight, vUv - vec2(uTexel.x, 0.0)).r;
    float hR = texture2D(tHeight, vUv + vec2(uTexel.x, 0.0)).r;
    float hD = texture2D(tHeight, vUv - vec2(0.0, uTexel.y)).r;
    float hU = texture2D(tHeight, vUv + vec2(0.0, uTexel.y)).r;
    vec2 texKm = uTexel * uKm * 2.0;
    vec3 n = normalize(vec3(-(hR - hL) * uRelief / texKm.x, -(hU - hD) * uRelief / texKm.y, 1.0));
    gl_FragColor = vec4(n * 0.5 + 0.5, 1.0);
    return;
  }

  if (uLook == 0) {
    float t, v, g; fields(p, t, v, g);
    if (uMode == 1) {
      float h = land * (0.25 * smoothstep(0.3, 0.7, bs) + 0.6 * t - 0.25 * smoothstep(0.78, 0.97, v));
      gl_FragColor = vec4(max(h, 0.0), 0.0, 0.0, 1.0);
      return;
    }
    vec3 L = mix(cLandLow, cLandHigh, smoothstep(0.2, 0.85, t));
    L *= 0.6 + 0.8 * g;
    L = mix(L, L * 0.3, smoothstep(0.72, 0.95, v));                 // dark eroded channels
    float streak = smoothstep(0.86, 0.99, ridged(p * 4.3 + 7.0 * vec2(t)));
    L = mix(L, cLandHigh * 1.25, streak * 0.35);                    // pale dry riverbeds
    L *= mix(0.8, 1.0, smoothstep(0.35, 0.8, bs));                  // darker near coast
    float sn = fbm3(p * vec2(1.5, 4.0));
    vec3 S = mix(cSeaDeep, cSeaShallow, smoothstep(0.02, 0.75, bl)) * (0.8 + 0.4 * sn);
    vec3 col = mix(S, L, land);
    vec4 d = texture2D(tDecor, vUv);
    col = mix(col, toLin(d.rgb), d.a);
    gl_FragColor = vec4(col, 1.0);
  } else {
    float t = fbm(p * 1.4);
    float r = ridged(p * 1.9 + vec2(t * 2.0));
    float plateau = smoothstep(0.10, 0.55, bs);
    if (uMode == 1) {
      float inland = smoothstep(0.45, 0.9, bs);
      float h = plateau * (0.50 + 0.22 * smoothstep(0.5, 0.95, bl))
              + land * inland * (0.30 * r * smoothstep(0.35, 0.75, t) + 0.05 * fbm3(p * 7.0));
      h += (1.0 - land) * 0.004 * fbm3(p * vec2(6.0, 18.0));
      gl_FragColor = vec4(h, 0.0, 0.0, 1.0);
      return;
    }
    vec3 L = mix(cLandLow, cLandHigh, 0.45 + 0.55 * smoothstep(0.25, 0.8, t));
    L *= 0.985 + 0.03 * fbm3(p * 9.0);
    float prox = smoothstep(0.0, 0.8, bl);
    vec3 S = mix(cSeaDeep, cSeaShallow, prox);
    S *= 0.97 + 0.06 * fbm3(p * vec2(3.0, 9.0));
    float foam = smoothstep(0.18, 0.45, bs) * (1.0 - land);
    S = mix(S, vec3(0.88, 0.92, 0.93), foam * 0.55);
    vec3 col = mix(S, L, land);
    vec4 d = texture2D(tDecor, vUv);
    col = mix(col, toLin(d.rgb), d.a);
    gl_FragColor = vec4(col, 1.0);
  }
}
`;

function canvas(w, h) {
	const c = document.createElement('canvas');
	c.width = w; c.height = h;
	return c;
}

// polysList: array of feature polygon lists ([{outer, holes}])
function tracePolys(ctx, polys, toPx) {
	ctx.beginPath();
	for (const p of polys) {
		for (const ring of [p.outer, ...p.holes]) {
			ring.forEach((q, i) => {
				const [x, y] = toPx(q);
				if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
			});
			ctx.closePath();
		}
	}
}

export function bakeGround(renderer, opts) {
	const { extent, texSize, landPolys, featurePolys, look, focusSize, texPxPerScreenPx } = opts;
	const [ex0, ey0, ex1, ey1] = extent;
	const ew = ex1 - ex0, eh = ey1 - ey0;
	const W = ew >= eh ? texSize : Math.round((texSize * ew) / eh);
	const H = ew >= eh ? Math.round((texSize * eh) / ew) : texSize;
	const toPxS = (s) => (q) => [((q[0] - ex0) / ew) * W * s, ((ey1 - q[1]) / eh) * H * s];
	const toPx = toPxS(1);

	// land mask (union of basemap land + all features)
	const mask = canvas(W, H);
	let ctx = mask.getContext('2d');
	ctx.fillStyle = '#000'; ctx.fillRect(0, 0, W, H);
	ctx.fillStyle = '#fff';
	for (const polys of [...landPolys, ...featurePolys]) { tracePolys(ctx, polys, toPx); ctx.fill('evenodd'); }

	const blurred = (scale, km) => {
		const c = canvas(Math.max(8, Math.round(W * scale)), Math.max(8, Math.round(H * scale)));
		const g = c.getContext('2d');
		const r = Math.max(0.5, (km / ew) * c.width);
		g.fillStyle = '#000'; g.fillRect(0, 0, c.width, c.height);
		g.filter = `blur(${r.toFixed(2)}px)`;
		g.drawImage(mask, 0, 0, c.width, c.height);
		return c;
	};
	const blurS = blurred(0.25, focusSize * 0.012);
	const blurL = blurred(0.125, focusSize * 0.09);

	// draped decor: neighbour tint + (non-glow looks) borders
	const decor = canvas(W, H);
	ctx = decor.getContext('2d');
	ctx.clearRect(0, 0, W, H);
	const lw = Math.max(1, look.border_width_px * texPxPerScreenPx);
	if (look.neighbor_fill_opacity > 0) {
		ctx.globalAlpha = look.neighbor_fill_opacity;
		ctx.fillStyle = look.neighbor_fill;
		for (const polys of featurePolys) { tracePolys(ctx, polys, toPx); ctx.fill('evenodd'); }
		ctx.globalAlpha = 1;
	}
	if (!(look.border_glow > 0) && look.border_width_px > 0) {
		ctx.strokeStyle = look.border_color;
		ctx.globalAlpha = 0.45;
		ctx.lineWidth = lw;
		ctx.lineJoin = 'round';
		for (const polys of featurePolys) { tracePolys(ctx, polys, toPx); ctx.stroke(); }
		ctx.globalAlpha = 1;
	}

	// emissive borders (glow looks)
	let emissive = null;
	if (look.border_glow > 0 && look.border_width_px > 0) {
		emissive = canvas(W, H);
		ctx = emissive.getContext('2d');
		ctx.fillStyle = '#000'; ctx.fillRect(0, 0, W, H);
		ctx.lineJoin = 'round';
		ctx.strokeStyle = look.border_color;
		ctx.shadowColor = look.border_color;
		ctx.shadowBlur = lw * 5;
		ctx.lineWidth = lw * 1.6;
		ctx.globalAlpha = 0.55;
		for (const polys of featurePolys) { tracePolys(ctx, polys, toPx); ctx.stroke(); }
		ctx.shadowBlur = 0;
		ctx.globalAlpha = 1;
		ctx.lineWidth = lw * 0.7;
		ctx.strokeStyle = '#' + new THREE.Color(look.border_color).lerp(new THREE.Color('#ffffff'), 0.2).getHexString();
		for (const polys of featurePolys) { tracePolys(ctx, polys, toPx); ctx.stroke(); }
	}

	const tex = (c) => {
		const t = new THREE.CanvasTexture(c);
		t.minFilter = THREE.LinearFilter; t.magFilter = THREE.LinearFilter; t.generateMipmaps = false;
		return t;
	};
	const tMask = tex(mask), tBlurS = tex(blurS), tBlurL = tex(blurL), tDecor = tex(decor);

	const rt = (type, mips) => {
		const r = new THREE.WebGLRenderTarget(W, H, {
			type, format: THREE.RGBAFormat, depthBuffer: false,
			minFilter: mips ? THREE.LinearMipmapLinearFilter : THREE.LinearFilter, magFilter: THREE.LinearFilter,
			generateMipmaps: mips, wrapS: THREE.ClampToEdgeWrapping, wrapT: THREE.ClampToEdgeWrapping,
		});
		r.texture.anisotropy = mips ? 8 : 1;
		return r;
	};
	const albedoRT = rt(THREE.HalfFloatType, true);
	const heightRT = rt(THREE.HalfFloatType, false);
	const normalRT = rt(THREE.UnsignedByteType, true);

	const col = (h) => new THREE.Color(h);
	const mat = new THREE.ShaderMaterial({
		vertexShader: VERT, fragmentShader: FRAG, depthTest: false, depthWrite: false,
		uniforms: {
			tMask: { value: tMask }, tBlurS: { value: tBlurS }, tBlurL: { value: tBlurL }, tDecor: { value: tDecor },
			tHeight: { value: null }, uMode: { value: 0 }, uLook: { value: look.name === 'clay_white' ? 1 : 0 },
			uKm: { value: new THREE.Vector2(ew, eh) }, uTexel: { value: new THREE.Vector2(1 / W, 1 / H) },
			uFreq: { value: 1 / (focusSize * (look.name === 'clay_white' ? 0.28 : 0.13)) }, uRelief: { value: opts.reliefKm }, uSeed: { value: opts.seed || 0 },
			cLandLow: { value: col(look.land_low) }, cLandHigh: { value: col(look.land_high) },
			cSeaDeep: { value: col(look.sea_deep) }, cSeaShallow: { value: col(look.sea_shallow) },
		},
	});
	const quad = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), mat);
	const sc = new THREE.Scene(); sc.add(quad);
	const cam = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);
	const prevTarget = renderer.getRenderTarget();
	const prevTM = renderer.toneMapping;
	renderer.toneMapping = THREE.NoToneMapping;
	for (const [mode, target] of [[0, albedoRT], [1, heightRT]]) {
		mat.uniforms.uMode.value = mode;
		renderer.setRenderTarget(target); renderer.render(sc, cam);
	}
	mat.uniforms.uMode.value = 2; mat.uniforms.tHeight.value = heightRT.texture;
	renderer.setRenderTarget(normalRT); renderer.render(sc, cam);
	renderer.setRenderTarget(prevTarget);
	renderer.toneMapping = prevTM;
	mat.dispose(); quad.geometry.dispose();
	[tMask, tBlurS, tBlurL, tDecor].forEach((t) => t.dispose());

	let emissiveTex = null;
	if (emissive) { emissiveTex = tex(emissive); emissiveTex.colorSpace = THREE.SRGBColorSpace; emissiveTex.generateMipmaps = true; emissiveTex.minFilter = THREE.LinearMipmapLinearFilter; emissiveTex.anisotropy = 8; }

	// CPU height lookup (reads the exact GPU texel the displacement uses)
	const buf = new Uint16Array(4);
	const heightAt = (x, y) => {
		const px = Math.min(W - 1, Math.max(0, Math.floor(((x - ex0) / ew) * W)));
		const py = Math.min(H - 1, Math.max(0, Math.floor(((y - ey0) / eh) * H)));
		renderer.readRenderTargetPixels(heightRT, px, py, 1, 1, buf);
		return THREE.DataUtils.fromHalfFloat(buf[0]);
	};
	return { W, H, albedo: albedoRT.texture, height: heightRT.texture, normal: normalRT.texture, emissive: emissiveTex, heightAt };
}

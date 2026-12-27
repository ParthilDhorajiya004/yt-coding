// Look presets. Every key can be overridden from shot.params (same name).
// Colours are CSS hex strings.

export const LOOKS = {
	glow_dark: {
		background: '#05070b',
		land_low: '#2b2824', // dark rock
		land_high: '#8a8178', // light rock / dry riverbeds
		sea_deep: '#0a1426',
		sea_shallow: '#1e3152',
		relief_km_ratio: 0.006, // terrain relief as fraction of the focus size
		neighbor_fill: '#1a2a6a', // tint on non-highlighted features
		neighbor_fill_opacity: 0.42,
		border_color: '#2f7bff', // thin glow border of non-highlighted features
		border_width_px: 1.5,
		border_glow: 1.0,
		highlight_color: '#ffb000',
		highlight_height_ratio: 0.06, // slab height as fraction of focus size
		highlight_texture: 0.5, // how much terrain detail shows through the fill (0..1)
		outline_width_px: 3,
		bloom_strength: 0.6,
		bloom_radius: 0.45,
		bloom_threshold: 0.72,
		exposure: 1.0,
		tone_mapping: 'neutral',
		vignette: 0.55,
		pitch_deg: 58,
		heading_deg: 0,
		fov_deg: 32,
		frame_fill: 0.9,
		sun_azimuth_deg: 135, // from north, clockwise
		sun_elevation_deg: 38,
		shadows: false,
		pin_style: 'beacon',
		pin_color: '#ff3b3b',
		grain: 0.0,
	},
	clay_white: {
		background: '#e9eef0',
		land_low: '#ebe8e2',
		land_high: '#fbfaf7',
		sea_deep: '#c2dde9',
		sea_shallow: '#e4f1f5',
		relief_km_ratio: 0.016,
		neighbor_fill: '#000000',
		neighbor_fill_opacity: 0.0,
		border_color: '#a8a39a', // soft grey admin borders (draped, not glowing)
		border_width_px: 1.6,
		border_glow: 0.0,
		highlight_color: '#ffffff',
		highlight_height_ratio: 0.016,
		highlight_texture: 0.0,
		outline_width_px: 0,
		bloom_strength: 0.0,
		bloom_radius: 0.4,
		bloom_threshold: 0.95,
		exposure: 1.18,
		tone_mapping: 'neutral',
		vignette: 0.22,
		pitch_deg: 52,
		heading_deg: 0,
		fov_deg: 30,
		frame_fill: 0.8,
		sun_azimuth_deg: 300,
		sun_elevation_deg: 32,
		shadows: true,
		pin_style: 'pin',
		pin_color: '#e8473a',
		grain: 0.0,
	},
};

export function resolveLook(params) {
	const name = params.look && LOOKS[params.look] ? params.look : 'glow_dark';
	const out = { name, ...LOOKS[name] };
	for (const k of Object.keys(LOOKS[name])) if (params[k] !== undefined) out[k] = params[k];
	return out;
}

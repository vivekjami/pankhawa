/**
 * Wind colour field under the particles: speed (or tailwind for migrants) for every grid
 * point, so the whole field is readable at a glance and the particles show direction.
 */
import type { Map } from 'maplibre-gl';
import { paintMercator, ramp, setLayerVisible, upsertCanvasLayer } from '$lib/map/overlay';
import type { BlendedWind } from './field';
import { tail, type Heading } from './tailwind';

export const HEAT_ID = 'wind-heat';

/** Speed in m/s -> colour. Blues and cyans only: cyan means air (A§11.7). */
export const SPEED_STOPS = [
	[0, 10, 24, 48, 0],
	[2, 12, 40, 84, 70],
	[5, 16, 78, 128, 130],
	[9, 18, 120, 160, 165],
	[14, 36, 170, 190, 190],
	[20, 110, 215, 225, 210],
	[28, 200, 240, 250, 225],
	[38, 255, 255, 255, 235]
] as const;

/** Tail component in m/s (positive helps) -> colour. */
export const TAIL_STOPS = [
	[-12, 248, 113, 113, 220],
	[-3, 248, 113, 113, 110],
	[-1, 200, 211, 230, 20],
	[1, 200, 211, 230, 20],
	[3, 74, 222, 128, 110],
	[12, 74, 222, 128, 220]
] as const;
export const TAIL_STOPS_CB = [
	[-12, 251, 146, 60, 220],
	[-3, 251, 146, 60, 110],
	[-1, 200, 211, 230, 20],
	[1, 200, 211, 230, 20],
	[3, 96, 165, 250, 110],
	[12, 96, 165, 250, 220]
] as const;

const speedRamp = ramp(SPEED_STOPS);
const tailRamp = ramp(TAIL_STOPS);
const tailRampCb = ramp(TAIL_STOPS_CB);

/** CSS gradient matching a ramp, for the legend. */
export function cssGradient(
	stops: readonly (readonly number[])[],
	max = stops[stops.length - 1][0]
) {
	const min = stops[0][0];
	const parts = stops.map(
		(s) =>
			`rgba(${s[1]},${s[2]},${s[3]},${Math.max(0.25, s[4] / 255).toFixed(2)}) ${(((s[0] - min) / (max - min)) * 100).toFixed(0)}%`
	);
	return `linear-gradient(90deg, ${parts.join(', ')})`;
}

const MIN_INTERVAL_MS = 180;

export class WindHeat {
	private canvas = document.createElement('canvas');
	private wind: BlendedWind | null = null;
	private heading: Heading | null = null;
	private colorBlind = false;
	private visible = true;
	private last = 0;
	private pending = 0;

	constructor(
		private map: Map,
		private before?: string
	) {}

	set(wind: BlendedWind): void {
		this.wind = wind;
		this.schedule();
	}

	setTailwind(h: Heading | null, colorBlind: boolean): void {
		this.heading = h;
		this.colorBlind = colorBlind;
		this.schedule(true);
	}

	setVisible(on: boolean): void {
		this.visible = on;
		setLayerVisible(this.map, HEAT_ID, on);
		if (on) this.schedule(true);
	}

	/** Redraw at most every MIN_INTERVAL_MS: while playing, wind changes every frame. */
	private schedule(now = false): void {
		if (this.pending) return;
		const wait = now ? 0 : Math.max(0, MIN_INTERVAL_MS - (performance.now() - this.last));
		this.pending = window.setTimeout(() => {
			this.pending = 0;
			this.draw();
		}, wait);
	}

	private draw(): void {
		const w = this.wind;
		if (!w || !this.visible) return;
		this.last = performance.now();
		const g = w.a.geom;
		const b = {
			west: g.west,
			south: g.south,
			east: g.east + w.a.dx * (w.a.wraps ? 1 : 0),
			north: g.north
		};
		// ~1 output pixel per grid point; Mercator rows need a few more near the poles
		const cols = Math.min(g.width, 720);
		const rows = Math.min(Math.round(g.height * 1.4), 512);
		const uv = new Float32Array(2);
		const h = this.heading;
		const tr = this.colorBlind ? tailRampCb : tailRamp;
		paintMercator(this.canvas, b, cols, rows, (lon, lat, out) => {
			if (!w.sample(lon, lat, uv)) return false;
			if (h) tr(tail(uv[0], uv[1], h), out);
			else speedRamp(Math.hypot(uv[0], uv[1]), out);
			return true;
		});
		upsertCanvasLayer(this.map, HEAT_ID, this.canvas, b, { opacity: 0.75, before: this.before });
	}
}

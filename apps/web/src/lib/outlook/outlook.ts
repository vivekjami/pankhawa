/**
 * Migration outlook (ARCHITECTURE §8.5): three nights of predicted arrivals on the O25 grid,
 * drawn as an amber glow (amber means birds, A§11.7), plus the "why" for a tapped cell.
 */
import type { Map } from 'maplibre-gl';
import { cellId, O25 } from '$lib/data/grids';
import type { Night, OutlookMeta, ReasonsTile } from '$lib/data/types';
import { paintMercator, ramp, setLayerVisible, upsertCanvasLayer } from '$lib/map/overlay';

export const OUTLOOK_ID = 'outlook';
export const RATINGS = ['Low', 'Normal', 'Good', 'Big'] as const;

export interface OutlookNight {
	night: string;
	n: number;
	width: number;
	height: number;
	geom: OutlookMeta['grid'];
	/** Arrival index, -2..+2; NaN where there is no data. */
	intensity: Float32Array;
	/** Confidence 0..1. */
	confidence: Float32Array;
	rating: Uint8Array;
}

/** Decode a night PNG's RGBA pixels (R intensity, G confidence, B rating, A mask). */
export function decodeOutlook(
	rgba: Uint8ClampedArray | Uint8Array,
	meta: OutlookMeta,
	n: number
): OutlookNight {
	const { width, height } = meta.grid;
	const [lo, hi] = meta.encoding?.intensityRange ?? [-2, 2];
	const noData = meta.encoding?.noData ?? 255;
	const size = width * height;
	const intensity = new Float32Array(size);
	const confidence = new Float32Array(size);
	const rating = new Uint8Array(size);
	for (let i = 0; i < size; i++) {
		const r = rgba[i * 4];
		const a = rgba[i * 4 + 3];
		if (a === 0 || r === noData) {
			intensity[i] = NaN;
			continue;
		}
		intensity[i] = lo + (r / 250) * (hi - lo);
		confidence[i] = rgba[i * 4 + 1] / 250;
		rating[i] = rgba[i * 4 + 2];
	}
	const night = meta.nights.find((x) => x.n === n)?.night ?? '';
	return { night, n, width, height, geom: meta.grid, intensity, confidence, rating };
}

/** Nearest-cell value at lon/lat, or null outside the grid or where there is no data. */
export function outlookAt(
	o: OutlookNight,
	lon: number,
	lat: number
): { intensity: number; confidence: number; rating: (typeof RATINGS)[number] } | null {
	const g = o.geom;
	const col = Math.round(((lon - g.west) / (g.east - g.west)) * (o.width - 1));
	const row = Math.round(((g.north - lat) / (g.north - g.south)) * (o.height - 1));
	if (col < 0 || row < 0 || col >= o.width || row >= o.height) return null;
	const i = row * o.width + col;
	if (Number.isNaN(o.intensity[i])) return null;
	return {
		intensity: o.intensity[i],
		confidence: o.confidence[i],
		rating: RATINGS[Math.min(3, o.rating[i])]
	};
}

/**
 * Which outlook night a moment belongs to: the night that starts on the evening of its IST
 * date (before noon IST counts as the night before). Clamped to the nights available.
 */
export function nightFor(ms: number, nights: string[]): string | null {
	if (!nights.length) return null;
	const ist = new Date(ms + 5.5 * 3_600_000 - 12 * 3_600_000);
	const day = ist.toISOString().slice(0, 10);
	if (day <= nights[0]) return nights[0];
	if (day >= nights[nights.length - 1]) return nights[nights.length - 1];
	return nights.includes(day) ? day : nights[0];
}

/** Arrival index -> amber glow; below "normal" fades out so only real movement shows. */
export const OUTLOOK_STOPS = [
	[-2, 255, 179, 71, 0],
	[-0.4, 255, 179, 71, 0],
	[0.2, 255, 179, 71, 70],
	[0.8, 255, 150, 60, 140],
	[1.4, 255, 107, 44, 200],
	[2, 255, 70, 90, 235]
] as const;
const outlookRamp = ramp(OUTLOOK_STOPS);

/** Plain words for the model's reason keys (reason_templates.json is not published yet). */
const REASONS: Record<string, string> = {
	tail_p850_strong: 'Strong tailwind at 1.5 km',
	tail_p850_moderate: 'Helpful tailwind at 1.5 km',
	headwind_p850: 'Headwind at 1.5 km',
	clear_sky: 'Clear skies',
	rain_night: 'Rain overnight',
	after_front: 'Just after a weather front',
	backlog: 'Birds held back by bad weather are ready to go',
	light_winds: 'Light winds aloft',
	strong_winds_p850: 'Strong winds at 1.5 km',
	cloudy: 'Heavy cloud'
};

/**
 * How to name the outlook. Model versions 0.x are weather rules (ADR-013): they score how good
 * the night's weather is for migrating birds, not how many birds will move. 1.x and later are
 * the trained model (ARCHITECTURE §10).
 */
export function outlookWording(modelVersion: string | undefined): {
	title: string;
	sub: string;
	note: string;
} {
	if (!modelVersion || /^outlook-v0\./.test(modelVersion))
		return {
			title: 'Flying conditions',
			sub: 'Night weather for migrants',
			note: 'Scored from the forecast: tailwind, rain and cloud. Not a bird count.'
		};
	return {
		title: 'Migration outlook',
		sub: 'Migration forecast',
		note: 'Predicted from the forecast and years of eBird checklists.'
	};
}
export function reasonText(key: string): string {
	return REASONS[key] ?? key.replace(/_/g, ' ');
}

export class OutlookLayer {
	private canvas = document.createElement('canvas');
	private metaP: Promise<OutlookMeta> | null = null;
	private nights = new globalThis.Map<number, Promise<OutlookNight>>();
	private tiles = new globalThis.Map<string, Promise<ReasonsTile | null>>();
	current: OutlookNight | null = null;
	private token = 0;

	constructor(
		private map: Map,
		private base: string,
		private run: string,
		private before?: string
	) {}

	private meta(): Promise<OutlookMeta> {
		this.metaP ??= fetch(`${this.base}/v1/outlook/${this.run}/meta.json`).then((r) => {
			if (!r.ok) throw new Error(`outlook meta: HTTP ${r.status}`);
			return r.json() as Promise<OutlookMeta>;
		});
		return this.metaP;
	}

	private load(n: number): Promise<OutlookNight> {
		let p = this.nights.get(n);
		if (!p) {
			p = this.meta().then(async (meta) => {
				const file = meta.nights.find((x) => x.n === n)?.file ?? `night${n}.png`;
				const res = await fetch(`${this.base}/v1/outlook/${this.run}/${file}`);
				if (!res.ok) throw new Error(`outlook night ${n}: HTTP ${res.status}`);
				const bmp = await createImageBitmap(await res.blob(), { colorSpaceConversion: 'none' });
				const c = new OffscreenCanvas(bmp.width, bmp.height);
				const ctx = c.getContext('2d', { willReadFrequently: true })!;
				ctx.drawImage(bmp, 0, 0);
				return decodeOutlook(ctx.getImageData(0, 0, bmp.width, bmp.height).data, meta, n);
			});
			p.catch(() => this.nights.delete(n));
			this.nights.set(n, p);
		}
		return p;
	}

	/** Show the night with this date (YYYY-MM-DD). */
	async show(night: string): Promise<void> {
		const my = ++this.token;
		const meta = await this.meta();
		const n = meta.nights.find((x) => x.night === night)?.n ?? 1;
		const o = await this.load(n);
		if (my !== this.token) return;
		this.current = o;
		const g = o.geom;
		const half = 0.125; // cell edges, not centres
		const b = {
			west: g.west - half,
			east: g.east + half,
			south: g.south - half,
			north: g.north + half
		};
		paintMercator(this.canvas, b, o.width * 2, Math.round(o.height * 2.2), (lon, lat, out) => {
			const v = outlookAt(o, lon, lat);
			if (!v) return false;
			outlookRamp(v.intensity, out);
			out[3] *= 0.55 + 0.45 * v.confidence;
			return true;
		});
		upsertCanvasLayer(this.map, OUTLOOK_ID, this.canvas, b, { opacity: 0.85, before: this.before });
	}

	setVisible(on: boolean): void {
		setLayerVisible(this.map, OUTLOOK_ID, on);
	}

	/** All three nights at a point, for the place card. */
	async allAt(lon: number, lat: number) {
		const meta = await this.meta();
		return Promise.all(
			meta.nights.map(async (x) => ({
				night: x.night,
				value: outlookAt(await this.load(x.n), lon, lat)
			}))
		);
	}

	/** The model's reasons for the cell at lon/lat, per night (n1..n3), if it has any. */
	async reasonsAt(
		lon: number,
		lat: number
	): Promise<{ n1?: Night; n2?: Night; n3?: Night } | null> {
		const id = cellId(O25, lat, lon);
		if (!id) return null;
		const lat0 = Math.floor(lat / 5) * 5;
		const lon0 = Math.floor(lon / 5) * 5;
		const key = `${lat0}_${lon0}`;
		let p = this.tiles.get(key);
		if (!p) {
			p = fetch(`${this.base}/v1/outlook/${this.run}/reasons/${key}.json`)
				.then((r) => (r.ok ? (r.json() as Promise<ReasonsTile>) : null))
				.catch(() => null);
			this.tiles.set(key, p);
		}
		const tile = await p;
		return tile?.cells[id] ?? null;
	}
}

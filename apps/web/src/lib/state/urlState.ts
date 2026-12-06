/** URL state (ARCHITECTURE §11.4, P1-MAP-05): lat, lon, z, t, lvl, layers. Pure, so it is testable. */
import type { View } from '$lib/map/createMap';

export const LEVELS = ['sfc', 'p925', 'p850', 'p700'] as const;
export type Level = (typeof LEVELS)[number];
export const LAYERS = ['wind', 'birds', 'outlook', 'tracks'] as const;
export type Layer = (typeof LAYERS)[number];

export interface UrlState {
	view?: View;
	/** Valid time, ISO UTC (e.g. 20261206T12Z, as in A§11.4). */
	t?: string;
	lvl: Level;
	layers: Layer[];
}

const DEFAULT_LAYERS: Layer[] = ['wind', 'birds', 'outlook', 'tracks'];
const TIME = /^\d{8}T\d{2}Z$/;

function num(v: string | null, lo: number, hi: number): number | undefined {
	if (v === null || v.trim() === '') return undefined;
	const n = Number(v);
	return Number.isFinite(n) && n >= lo && n <= hi ? n : undefined;
}

export function parseUrlState(params: URLSearchParams): UrlState {
	const lat = num(params.get('lat'), -90, 90);
	const lon = num(params.get('lon'), -180, 180);
	const z = num(params.get('z'), 0, 22);
	const t = params.get('t');
	const lvl = params.get('lvl');
	const raw = params.get('layers');
	const layers =
		raw === null
			? DEFAULT_LAYERS
			: raw.split(',').filter((l): l is Layer => (LAYERS as readonly string[]).includes(l));
	return {
		view:
			lat !== undefined && lon !== undefined && z !== undefined ? { lat, lon, zoom: z } : undefined,
		t: t && TIME.test(t) ? t : undefined,
		lvl: (LEVELS as readonly string[]).includes(lvl ?? '') ? (lvl as Level) : 'sfc',
		layers
	};
}

export function serializeUrlState(s: Partial<UrlState>): string {
	const p = new URLSearchParams();
	if (s.view) {
		p.set('lat', s.view.lat.toFixed(3));
		p.set('lon', s.view.lon.toFixed(3));
		p.set('z', s.view.zoom.toFixed(2));
	}
	if (s.t) p.set('t', s.t);
	if (s.lvl && s.lvl !== 'sfc') p.set('lvl', s.lvl);
	if (s.layers && s.layers.join() !== DEFAULT_LAYERS.join()) p.set('layers', s.layers.join(','));
	return p.toString();
}

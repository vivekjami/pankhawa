/**
 * Tagged-bird journeys (A§6.7, §12.2; layer 5 in A§11: "amber line with fading tail, bright
 * head"). Each route is drawn faint at its start and bright toward its latest point; a glowing
 * head replays the journey on a loop, so where the birds went, and how fast, is visible.
 */
import type { GeoJSONSource, Map } from 'maplibre-gl';
import type { TracksIndex } from '$lib/data/types';
import { speciesName } from '$lib/data/species';

export type TrackInfo = TracksIndex['tracks'][number];
export interface Track {
	info: TrackInfo;
	name: string;
	/** [lon, lat] per point, in time order. */
	coords: [number, number][];
	/** Epoch ms per point. */
	times: number[];
}

export const TRACK_LINE = 'tracks-line';
export const TRACK_HEAD = 'tracks-head';
const LINE_SRC = 'tracks-line';
const TRAIL_SRC = 'tracks-trail';
const HEAD_SRC = 'tracks-head';
const IDS = ['tracks-line', 'tracks-trail', 'tracks-head-glow', 'tracks-head', 'tracks-label'];

const REPLAY_MS = 14_000; // one journey replay
const HOLD_MS = 2_500; // pause on the latest position before replaying
const TRAIL_FRAC = 0.12; // the bright tail, as a share of the journey

export async function loadTracksIndex(base: string): Promise<TracksIndex> {
	const res = await fetch(`${base}/v1/tracks/index.json`);
	if (!res.ok) throw new Error(`tracks index: HTTP ${res.status}`);
	return (await res.json()) as TracksIndex;
}

export async function loadTrack(base: string, info: TrackInfo): Promise<Track> {
	const res = await fetch(`${base}/v1/tracks/${info.file}`);
	if (!res.ok) throw new Error(`track ${info.file}: HTTP ${res.status}`);
	const { geojson } = await import('flatgeobuf');
	const coords: [number, number][] = [];
	const times: number[] = [];
	for await (const f of geojson.deserialize(new Uint8Array(await res.arrayBuffer()))) {
		const g = f.geometry as { type: string; coordinates: number[] };
		if (g.type !== 'Point') continue;
		coords.push([g.coordinates[0], g.coordinates[1]]);
		times.push(Date.parse(String((f.properties as { t?: string })?.t)));
	}
	return { info, name: speciesName(info.species), coords, times };
}

/** Position along a track at fraction f (0 = start, 1 = latest), by time. */
export function positionAt(t: Track, f: number): [number, number] {
	const n = t.times.length;
	if (n === 0) return [0, 0];
	const target = t.times[0] + (t.times[n - 1] - t.times[0]) * Math.min(1, Math.max(0, f));
	let i = 0;
	while (i < n - 2 && t.times[i + 1] < target) i++;
	const a = t.times[i];
	const b = t.times[i + 1] ?? a;
	const k = b > a ? (target - a) / (b - a) : 0;
	const p = t.coords[i];
	const q = t.coords[i + 1] ?? p;
	return [p[0] + (q[0] - p[0]) * k, p[1] + (q[1] - p[1]) * k];
}

/** Points from fraction f0 to f1, for the bright tail behind the head. */
function slice(t: Track, f0: number, f1: number): [number, number][] {
	const n = t.times.length;
	const span = t.times[n - 1] - t.times[0];
	const a = t.times[0] + span * Math.max(0, f0);
	const b = t.times[0] + span * f1;
	const out: [number, number][] = [positionAt(t, Math.max(0, f0))];
	for (let i = 0; i < n; i++) if (t.times[i] > a && t.times[i] < b) out.push(t.coords[i]);
	out.push(positionAt(t, f1));
	return out;
}

/** Great-circle-ish distance in km between two lon/lat points. */
export function km(a: [number, number], b: [number, number]): number {
	const r = Math.PI / 180;
	const x = (b[0] - a[0]) * Math.cos(((a[1] + b[1]) / 2) * r);
	return Math.hypot(x, b[1] - a[1]) * 111.2;
}

export class TracksLayer {
	tracks: Track[] = [];
	private raf = 0;
	private visible = true;
	private reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;

	constructor(private map: Map) {}

	show(tracks: Track[]): void {
		this.tracks = tracks.filter((t) => t.coords.length > 1);
		const map = this.map;
		const lines = {
			type: 'FeatureCollection' as const,
			features: this.tracks.map((t, id) => ({
				type: 'Feature' as const,
				id,
				properties: { id, name: t.name },
				geometry: { type: 'LineString' as const, coordinates: t.coords }
			}))
		};
		if (map.getSource(LINE_SRC)) {
			(map.getSource(LINE_SRC) as GeoJSONSource).setData(lines);
		} else {
			map.addSource(LINE_SRC, { type: 'geojson', data: lines, lineMetrics: true });
			map.addSource(TRAIL_SRC, { type: 'geojson', data: empty(), lineMetrics: true });
			map.addSource(HEAD_SRC, { type: 'geojson', data: empty() });
			// the whole route: faint where the journey began, warmer toward today
			map.addLayer({
				id: TRACK_LINE,
				type: 'line',
				source: LINE_SRC,
				layout: { 'line-cap': 'round', 'line-join': 'round' },
				paint: {
					'line-width': ['interpolate', ['linear'], ['zoom'], 2, 1.4, 6, 2.6],
					'line-gradient': [
						'interpolate',
						['linear'],
						['line-progress'],
						0,
						'rgba(255, 179, 71, 0.05)',
						0.7,
						'rgba(255, 179, 71, 0.4)',
						1,
						'rgba(255, 200, 120, 0.85)'
					]
				}
			});
			// the moving comet tail
			map.addLayer({
				id: 'tracks-trail',
				type: 'line',
				source: TRAIL_SRC,
				layout: { 'line-cap': 'round', 'line-join': 'round' },
				paint: {
					'line-width': ['interpolate', ['linear'], ['zoom'], 2, 2.6, 6, 4.5],
					'line-blur': 0.6,
					'line-gradient': [
						'interpolate',
						['linear'],
						['line-progress'],
						0,
						'rgba(255, 107, 44, 0)',
						1,
						'rgba(255, 230, 180, 1)'
					]
				}
			});
			map.addLayer({
				id: 'tracks-head-glow',
				type: 'circle',
				source: HEAD_SRC,
				paint: {
					'circle-radius': 14,
					'circle-color': '#ff9b3d',
					'circle-opacity': 0.3,
					'circle-blur': 1
				}
			});
			map.addLayer({
				id: TRACK_HEAD,
				type: 'circle',
				source: HEAD_SRC,
				paint: {
					'circle-radius': 4.5,
					'circle-color': '#fff4e0',
					'circle-stroke-width': 2,
					'circle-stroke-color': '#ff8a3d'
				}
			});
			map.addLayer({
				id: 'tracks-label',
				type: 'symbol',
				source: HEAD_SRC,
				layout: {
					'text-field': ['get', 'name'],
					'text-font': ['Noto Sans Medium'],
					'text-size': 11,
					'text-offset': [0, 1.3],
					'text-anchor': 'top',
					'text-allow-overlap': true
				},
				paint: { 'text-color': '#ffd29a', 'text-halo-color': '#070b14', 'text-halo-width': 1.5 }
			});
		}
		this.setVisible(this.visible);
		cancelAnimationFrame(this.raf);
		if (this.reduced) this.drawAt(1);
		else this.raf = requestAnimationFrame(this.tick);
	}

	private tick = (now: number): void => {
		this.raf = requestAnimationFrame(this.tick);
		if (!this.visible) return;
		const cycle = now % (REPLAY_MS + HOLD_MS);
		this.drawAt(Math.min(1, cycle / REPLAY_MS));
	};

	/** Heads and tails at fraction f of every journey (all replay together). */
	private drawAt(f: number): void {
		const heads = {
			type: 'FeatureCollection' as const,
			features: this.tracks.map((t, id) => ({
				type: 'Feature' as const,
				properties: { id, name: t.name },
				geometry: { type: 'Point' as const, coordinates: positionAt(t, f) }
			}))
		};
		const trails = {
			type: 'FeatureCollection' as const,
			features: this.tracks.map((t, id) => ({
				type: 'Feature' as const,
				properties: { id },
				geometry: { type: 'LineString' as const, coordinates: slice(t, f - TRAIL_FRAC, f) }
			}))
		};
		(this.map.getSource(HEAD_SRC) as GeoJSONSource | undefined)?.setData(heads);
		(this.map.getSource(TRAIL_SRC) as GeoJSONSource | undefined)?.setData(trails);
	}

	setVisible(on: boolean): void {
		this.visible = on;
		for (const id of IDS) {
			if (this.map.getLayer(id))
				this.map.setLayoutProperty(id, 'visibility', on ? 'visible' : 'none');
		}
	}

	/** The track under a screen point, if any (for tap-to-open). */
	trackAt(point: { x: number; y: number }): Track | null {
		const box: [[number, number], [number, number]] = [
			[point.x - 8, point.y - 8],
			[point.x + 8, point.y + 8]
		];
		const layers = [TRACK_LINE, TRACK_HEAD].filter((id) => this.map.getLayer(id));
		if (!layers.length) return null;
		const f = this.map.queryRenderedFeatures(box, { layers })[0];
		const id = f?.properties?.id;
		return typeof id === 'number' ? (this.tracks[id] ?? null) : null;
	}
}

function empty() {
	return { type: 'FeatureCollection' as const, features: [] };
}

/** Sightings overlay (P1-SIGHT-03): S05 cells as amber circles. Cell centres only, never exact points. */
import type { Map, GeoJSONSource } from 'maplibre-gl';
import { parseCellId } from '$lib/data/grids';
import type { Sightings } from '$lib/data/types';

/** Core radius by species count, shared by the dot and its ripples. */
const RADIUS = ['interpolate', ['linear'], ['get', 'species'], 1, 4, 30, 11, 60, 15] as const;

const SOURCE = 'sightings';
const LAYER = 'sightings-circles';
const HALO = 'sightings-halo';
const RIPPLE = ['sightings-ripple-a', 'sightings-ripple-b'];
const COUNT = 'sightings-count';
const ALL = [HALO, ...RIPPLE, LAYER, COUNT];

export interface CellProps {
	species: number;
	top: string;
}

export interface CellFeatureCollection {
	type: 'FeatureCollection';
	features: {
		type: 'Feature';
		geometry: { type: 'Point'; coordinates: [number, number] };
		properties: CellProps;
	}[];
}

export function toGeoJSON(s: Sightings): CellFeatureCollection {
	return {
		type: 'FeatureCollection',
		features: s.cells.map((c) => {
			const [lat, lon] = parseCellId(c.id);
			return {
				type: 'Feature',
				geometry: { type: 'Point', coordinates: [lon, lat] },
				properties: { species: c.species, top: c.top.join(',') }
			};
		})
	};
}

/**
 * A day's sightings file is replaced when a later run the same day finds more, so the request
 * carries the manifest's `generatedAt`: a new manifest means a fresh fetch, never a stale copy.
 */
export async function loadSightings(base: string, date: string, version = ''): Promise<Sightings> {
	const q = version ? `?v=${encodeURIComponent(version)}` : '';
	const res = await fetch(`${base}/v1/sightings/${date}.json${q}`);
	if (!res.ok) throw new Error(`sightings ${date}: HTTP ${res.status}`);
	return (await res.json()) as Sightings;
}

/** Add (or update) the layer. Amber means birds (A§11.7); more species means a larger, deeper circle. */
export function showSightings(map: Map, data: Sightings): void {
	const fc = toGeoJSON(data);
	const src = map.getSource(SOURCE) as GeoJSONSource | undefined;
	if (src) {
		src.setData(fc);
		return;
	}
	map.addSource(SOURCE, { type: 'geojson', data: fc });
	map.addLayer({
		id: HALO,
		type: 'circle',
		source: SOURCE,
		paint: {
			'circle-radius': ['interpolate', ['linear'], ['get', 'species'], 1, 14, 30, 34, 60, 46],
			'circle-color': '#ff9b3d',
			'circle-opacity': 0.22,
			'circle-blur': 1
		}
	});
	for (const id of RIPPLE) {
		map.addLayer({
			id,
			type: 'circle',
			source: SOURCE,
			paint: {
				'circle-radius': RADIUS as unknown as number,
				'circle-color': 'rgba(0,0,0,0)',
				'circle-stroke-color': '#ffb347',
				'circle-stroke-width': 1.2,
				'circle-stroke-opacity': 0
			}
		});
	}
	map.addLayer({
		id: LAYER,
		type: 'circle',
		source: SOURCE,
		paint: {
			'circle-radius': RADIUS as unknown as number,
			'circle-color': ['interpolate', ['linear'], ['get', 'species'], 1, '#ffb347', 40, '#ff6b2c'],
			'circle-opacity': 0.95,
			'circle-stroke-width': 1.5,
			'circle-stroke-color': 'rgba(255, 220, 170, 0.55)'
		}
	});
	// the species count, readable once zoomed in a little
	map.addLayer({
		id: COUNT,
		type: 'symbol',
		source: SOURCE,
		minzoom: 4,
		layout: {
			'text-field': ['to-string', ['get', 'species']],
			'text-font': ['Noto Sans Medium'],
			'text-size': ['interpolate', ['linear'], ['get', 'species'], 1, 9, 40, 12],
			'text-allow-overlap': true
		},
		paint: { 'text-color': '#2a1200' }
	});
}

export function setSightingsVisible(map: Map, visible: boolean): void {
	for (const id of ALL) {
		if (map.getLayer(id)) map.setLayoutProperty(id, 'visibility', visible ? 'visible' : 'none');
	}
}

/**
 * Sonar-like ripples: two rings grow out of every hotspot and fade, half a beat apart, and
 * the halo breathes. Skipped for reduced motion. Returns a stop function.
 */
export function pulse(map: Map): () => void {
	if (matchMedia('(prefers-reduced-motion: reduce)').matches) return () => {};
	const PERIOD = 2600;
	let raf = 0;
	const tick = (t: number) => {
		if (map.getLayer(RIPPLE[0])) {
			RIPPLE.forEach((id, k) => {
				const f = (((t / PERIOD + k / 2) % 1) + 1) % 1; // 0..1
				map.setPaintProperty(id, 'circle-stroke-opacity', 0.8 * (1 - f) * (1 - f));
				map.setPaintProperty(id, 'circle-radius', [
					'*',
					RADIUS as unknown as number,
					1 + 2.2 * f
				] as unknown as number);
			});
			map.setPaintProperty(HALO, 'circle-opacity', 0.18 + 0.08 * Math.sin(t / 900));
		}
		raf = requestAnimationFrame(tick);
	};
	raf = requestAnimationFrame(tick);
	return () => cancelAnimationFrame(raf);
}

/** A pointer over hotspots; tapping anywhere opens the place card (see +page.svelte). */
export function enablePointer(map: Map): void {
	map.on('mouseenter', LAYER, () => (map.getCanvas().style.cursor = 'pointer'));
	map.on('mouseleave', LAYER, () => (map.getCanvas().style.cursor = ''));
}

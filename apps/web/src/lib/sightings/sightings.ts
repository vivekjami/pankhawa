/** Sightings overlay (P1-SIGHT-03): S05 cells as amber circles. Cell centres only, never exact points. */
import maplibregl, { type Map, type GeoJSONSource } from 'maplibre-gl';
import { parseCellId } from '$lib/data/grids';
import type { Sightings } from '$lib/data/types';

const SOURCE = 'sightings';
const LAYER = 'sightings-circles';
const HALO = 'sightings-halo';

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

export async function loadSightings(base: string, date: string): Promise<Sightings> {
	const res = await fetch(`${base}/v1/sightings/${date}.json`);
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
			'circle-radius': ['interpolate', ['linear'], ['get', 'species'], 1, 8, 30, 26],
			'circle-color': '#ffb347',
			'circle-opacity': 0.18,
			'circle-blur': 1
		}
	});
	map.addLayer({
		id: LAYER,
		type: 'circle',
		source: SOURCE,
		paint: {
			'circle-radius': ['interpolate', ['linear'], ['get', 'species'], 1, 3, 30, 11],
			'circle-color': ['interpolate', ['linear'], ['get', 'species'], 1, '#ffb347', 30, '#ff6b2c'],
			'circle-opacity': 0.85,
			'circle-stroke-width': 0.5,
			'circle-stroke-color': '#070b14'
		}
	});
}

export function setSightingsVisible(map: Map, visible: boolean): void {
	for (const id of [HALO, LAYER]) {
		if (map.getLayer(id)) map.setLayoutProperty(id, 'visibility', visible ? 'visible' : 'none');
	}
}

/** Soft pulse on the halo; skipped for reduced motion. Returns a stop function. */
export function pulse(map: Map): () => void {
	if (matchMedia('(prefers-reduced-motion: reduce)').matches) return () => {};
	let raf = 0;
	const tick = (t: number) => {
		if (map.getLayer(HALO)) {
			map.setPaintProperty(HALO, 'circle-opacity', 0.16 + 0.1 * Math.sin(t / 900));
		}
		raf = requestAnimationFrame(tick);
	};
	raf = requestAnimationFrame(tick);
	return () => cancelAnimationFrame(raf);
}

/** Tap a cell to see how many migrant species were seen and the most reported ones. */
export function enablePopup(map: Map): void {
	map.on('click', LAYER, (e) => {
		const f = e.features?.[0];
		if (!f) return;
		const { species, top } = f.properties as CellProps;
		const root = document.createElement('div');
		const h = document.createElement('strong');
		h.textContent = `${species} migrant species`;
		root.append(h);
		if (top) {
			const p = document.createElement('p');
			p.textContent = `Most reported (eBird codes): ${top.split(',').join(', ')}`;
			root.append(p);
		}
		const note = document.createElement('p');
		note.textContent = 'Approximate area, last 7 days.';
		root.append(note);
		new maplibregl.Popup({ closeButton: true, className: 'sight-popup' })
			.setLngLat((f.geometry as { coordinates: [number, number] }).coordinates)
			.setDOMContent(root)
			.addTo(map);
	});
	map.on('mouseenter', LAYER, () => (map.getCanvas().style.cursor = 'pointer'));
	map.on('mouseleave', LAYER, () => (map.getCanvas().style.cursor = ''));
}

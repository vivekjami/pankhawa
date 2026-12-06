/**
 * Map bootstrap (ARCHITECTURE §11, P1-MAP-04): MapLibre v5 on a globe, PMTiles basemap, and
 * an opening animation that fades in from black and settles on South Asia.
 */
import maplibregl from 'maplibre-gl';
import { Protocol } from 'pmtiles';
import { nightStyle } from './nightStyle';

export interface View {
	lat: number;
	lon: number;
	zoom: number;
}

/** South Asia, framed for a phone-sized globe. */
export const SOUTH_ASIA: View = { lat: 22, lon: 78, zoom: 3.2 };
const START: View = { lat: 15, lon: 78, zoom: 0.6 };

let protocolAdded = false;
function addPmtilesProtocol() {
	if (protocolAdded) return;
	maplibregl.addProtocol('pmtiles', new Protocol().tile);
	protocolAdded = true;
}

export interface CreateMapOptions {
	container: HTMLElement;
	dataBase: string;
	lang?: string;
	/** Where to open. Defaults to the opening animation ending on South Asia. */
	view?: View;
	/** Skip the opening animation (tests, reduced motion, deep links). */
	animate?: boolean;
}

export function createMap(opts: CreateMapOptions): maplibregl.Map {
	addPmtilesProtocol();
	const animate = opts.animate ?? !prefersReducedMotion();
	const target = opts.view ?? SOUTH_ASIA;
	const start = animate && !opts.view ? START : target;

	const map = new maplibregl.Map({
		container: opts.container,
		style: {
			...nightStyle({ dataBase: opts.dataBase, lang: opts.lang }),
			projection: { type: 'globe' }
		},
		center: [start.lon, start.lat],
		zoom: start.zoom,
		minZoom: 0.5,
		maxZoom: 10,
		attributionControl: { compact: true },
		pitchWithRotate: false,
		dragRotate: false
	});
	map.touchZoomRotate.disableRotation();

	if (animate && !opts.view) {
		opts.container.classList.add('opening');
		map.once('load', () => {
			// next frame, so the transition from black actually runs
			requestAnimationFrame(() => opts.container.classList.remove('opening'));
			map.easeTo({
				center: [target.lon, target.lat],
				zoom: target.zoom,
				duration: 2200,
				easing: (t) => 1 - Math.pow(1 - t, 3)
			});
		});
	}
	return map;
}

function prefersReducedMotion(): boolean {
	return (
		typeof matchMedia !== 'undefined' && matchMedia('(prefers-reduced-motion: reduce)').matches
	);
}

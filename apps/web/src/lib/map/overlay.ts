/**
 * Raster overlays drawn from lon/lat data (wind speed, migration outlook).
 *
 * MapLibre stretches an image source linearly in Web Mercator, so rows of a plain lat/lon
 * grid would drift north or south. We resample into rows that are evenly spaced in Mercator
 * y, then hand the canvas to a MapLibre canvas source. That keeps the overlay in the right
 * place on the globe and on the flat map, with no per-frame work while panning.
 */
import type { CanvasSource, Map } from 'maplibre-gl';

export interface Bounds {
	west: number;
	south: number;
	east: number;
	north: number;
}

const MAX_LAT = 85;
const rad = Math.PI / 180;
const mercY = (lat: number) => Math.log(Math.tan(Math.PI / 4 + (lat * rad) / 2));
const latOfMercY = (y: number) => (2 * Math.atan(Math.exp(y)) - Math.PI / 2) / rad;

/** Latitude of each output row, top to bottom, evenly spaced in Mercator y. */
export function mercatorRows(south: number, north: number, rows: number): Float64Array {
	const s = mercY(Math.max(-MAX_LAT, south));
	const n = mercY(Math.min(MAX_LAT, north));
	const out = new Float64Array(rows);
	for (let j = 0; j < rows; j++) {
		const y = n + ((s - n) * (j + 0.5)) / rows;
		out[j] = latOfMercY(y);
	}
	return out;
}

/** RGBA for a lon/lat, or null for transparent. Writes into `out` to avoid allocation. */
export type Painter = (lon: number, lat: number, out: Uint8ClampedArray) => boolean;

/** Paint `b` into `canvas` at cols x rows, with Mercator-spaced rows. */
export function paintMercator(
	canvas: HTMLCanvasElement,
	b: Bounds,
	cols: number,
	rows: number,
	paint: Painter
): void {
	if (canvas.width !== cols) canvas.width = cols;
	if (canvas.height !== rows) canvas.height = rows;
	const ctx = canvas.getContext('2d')!;
	const img = ctx.createImageData(cols, rows);
	const px = img.data;
	const lats = mercatorRows(b.south, b.north, rows);
	const rgba = new Uint8ClampedArray(4);
	for (let j = 0; j < rows; j++) {
		const lat = lats[j];
		for (let i = 0; i < cols; i++) {
			const lon = b.west + ((b.east - b.west) * (i + 0.5)) / cols;
			if (!paint(lon, lat, rgba)) continue;
			const k = (j * cols + i) * 4;
			px[k] = rgba[0];
			px[k + 1] = rgba[1];
			px[k + 2] = rgba[2];
			px[k + 3] = rgba[3];
		}
	}
	ctx.putImageData(img, 0, 0);
}

export function corners(
	b: Bounds
): [[number, number], [number, number], [number, number], [number, number]] {
	const n = Math.min(MAX_LAT, b.north);
	const s = Math.max(-MAX_LAT, b.south);
	return [
		[b.west, n],
		[b.east, n],
		[b.east, s],
		[b.west, s]
	];
}

/** Add the canvas as a raster layer, or refresh it (and its corners) if it is already there. */
export function upsertCanvasLayer(
	map: Map,
	id: string,
	canvas: HTMLCanvasElement,
	b: Bounds,
	opts: { opacity: number; before?: string }
): void {
	const src = map.getSource(id) as CanvasSource | undefined;
	if (!src) {
		map.addSource(id, { type: 'canvas', canvas, animate: false, coordinates: corners(b) });
		map.addLayer(
			{
				id,
				type: 'raster',
				source: id,
				paint: {
					'raster-opacity': opts.opacity,
					'raster-resampling': 'linear',
					'raster-fade-duration': 0,
					'raster-opacity-transition': { duration: 600 }
				}
			},
			opts.before && map.getLayer(opts.before) ? opts.before : undefined
		);
		return;
	}
	const c = corners(b);
	const old = src.coordinates;
	if (!old || old.some((p, k) => p[0] !== c[k][0] || p[1] !== c[k][1])) src.setCoordinates(c);
	// play() + pause() uploads the canvas once and repaints
	src.play();
	src.pause();
}

export function setLayerVisible(map: Map, id: string, on: boolean): void {
	if (map.getLayer(id)) map.setLayoutProperty(id, 'visibility', on ? 'visible' : 'none');
}

/** Linear colour ramp: stops of [value, r, g, b, a]. */
export function ramp(stops: readonly (readonly [number, number, number, number, number])[]) {
	return (v: number, out: Uint8ClampedArray): void => {
		if (v <= stops[0][0]) {
			out.set(stops[0].slice(1) as number[]);
			return;
		}
		for (let k = 1; k < stops.length; k++) {
			const b = stops[k];
			if (v <= b[0]) {
				const a = stops[k - 1];
				const t = (v - a[0]) / (b[0] - a[0]);
				for (let c = 0; c < 4; c++) out[c] = a[c + 1] + (b[c + 1] - a[c + 1]) * t;
				return;
			}
		}
		out.set(stops[stops.length - 1].slice(1) as number[]);
	};
}

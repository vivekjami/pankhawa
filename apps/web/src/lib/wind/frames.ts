/** Fetch and decode wind PNGs, with a small cache keyed by URL. */
import { WindField, rangeOf, type GridGeom } from './field';
import type { WindMeta } from '$lib/data/types';

export type GridName = 'r25' | 'g1';

const cache = new Map<string, Promise<WindField>>();
const MAX_CACHED = 24; // two frames x three heights x two grids, plus scrubbing headroom

export function frameUrl(
	base: string,
	run: string,
	grid: GridName,
	level: string,
	valid: string
): string {
	return `${base}/v1/wind/${run}/${grid}/${level}/${valid}.png`;
}

export async function loadMeta(base: string, run: string): Promise<WindMeta> {
	const res = await fetch(`${base}/v1/wind/${run}/meta.json`);
	if (!res.ok) throw new Error(`wind meta ${run}: HTTP ${res.status}`);
	return (await res.json()) as WindMeta;
}

export function loadFrame(
	base: string,
	run: string,
	meta: WindMeta,
	grid: GridName,
	level: string,
	valid: string
): Promise<WindField> {
	const url = frameUrl(base, run, grid, level, valid);
	let p = cache.get(url);
	if (!p) {
		p = decode(url, meta.grids[grid] as GridGeom, rangeOf(meta, valid, level));
		p.catch(() => cache.delete(url)); // do not cache failures
		cache.set(url, p);
		if (cache.size > MAX_CACHED) cache.delete(cache.keys().next().value as string);
	}
	return p;
}

async function decode(
	url: string,
	geom: GridGeom,
	range: ReturnType<typeof rangeOf>
): Promise<WindField> {
	const res = await fetch(url);
	if (!res.ok) throw new Error(`wind frame ${url}: HTTP ${res.status}`);
	// no colour management: the pixel values ARE the data
	const bmp = await createImageBitmap(await res.blob(), { colorSpaceConversion: 'none' });
	const c = new OffscreenCanvas(bmp.width, bmp.height);
	const ctx = c.getContext('2d', { willReadFrequently: true })!;
	ctx.drawImage(bmp, 0, 0);
	const px = ctx.getImageData(0, 0, bmp.width, bmp.height).data;
	if (bmp.width !== geom.width || bmp.height !== geom.height) {
		throw new Error(
			`wind frame ${url}: ${bmp.width}x${bmp.height}, expected ${geom.width}x${geom.height}`
		);
	}
	return WindField.fromRgba(geom, px, range);
}

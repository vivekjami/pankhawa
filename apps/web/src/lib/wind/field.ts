/**
 * Wind field (ARCHITECTURE §8.4, §11.5): decode an 8-bit wind PNG (R=u, G=v) into m/s and
 * sample it bilinearly. Two fields are blended by t so motion stays smooth while scrubbing.
 */
import type { WindMeta } from '$lib/data/types';

export interface GridGeom {
	west: number;
	south: number;
	east: number;
	north: number;
	width: number;
	height: number;
}
export interface Range {
	uMin: number;
	uMax: number;
	vMin: number;
	vMax: number;
}

export class WindField {
	readonly u: Float32Array;
	readonly v: Float32Array;
	readonly dx: number;
	readonly dy: number;
	/** True when the grid wraps around the globe in longitude (G1). */
	readonly wraps: boolean;

	constructor(
		readonly geom: GridGeom,
		u: Float32Array,
		v: Float32Array
	) {
		if (u.length !== geom.width * geom.height || v.length !== u.length) {
			throw new Error('wind field size does not match its grid');
		}
		this.u = u;
		this.v = v;
		this.dx = (geom.east - geom.west) / (geom.width - 1);
		this.dy = (geom.north - geom.south) / (geom.height - 1);
		this.wraps = Math.abs(this.dx * geom.width - 360) < 1e-6;
	}

	/** Build from RGBA pixels (row 0 = north) and the frame's value range. */
	static fromRgba(geom: GridGeom, rgba: Uint8ClampedArray | Uint8Array, r: Range): WindField {
		const n = geom.width * geom.height;
		const u = new Float32Array(n);
		const v = new Float32Array(n);
		for (let i = 0; i < n; i++) {
			u[i] = r.uMin + (rgba[i * 4] / 255) * (r.uMax - r.uMin);
			v[i] = r.vMin + (rgba[i * 4 + 1] / 255) * (r.vMax - r.vMin);
		}
		return new WindField(geom, u, v);
	}

	/** Bilinear sample at lon/lat; writes [u, v] into out. Returns false outside the grid. */
	sample(lon: number, lat: number, out: Float32Array | number[]): boolean {
		const g = this.geom;
		if (lat < g.south || lat > g.north) return false;
		let x = (lon - g.west) / this.dx;
		if (this.wraps) {
			x = ((x % g.width) + g.width) % g.width;
		} else if (lon < g.west || lon > g.east) {
			return false;
		}
		const y = (g.north - lat) / this.dy; // row 0 is north
		const x0 = Math.floor(x);
		const y0 = Math.min(Math.floor(y), g.height - 2);
		const fx = x - x0;
		const fy = y - y0;
		const x1 = this.wraps ? (x0 + 1) % g.width : Math.min(x0 + 1, g.width - 1);
		const xa = Math.min(x0, g.width - 1);
		const a = y0 * g.width + xa;
		const b = y0 * g.width + x1;
		const c = (y0 + 1) * g.width + xa;
		const d = (y0 + 1) * g.width + x1;
		const w00 = (1 - fx) * (1 - fy);
		const w10 = fx * (1 - fy);
		const w01 = (1 - fx) * fy;
		const w11 = fx * fy;
		out[0] = this.u[a] * w00 + this.u[b] * w10 + this.u[c] * w01 + this.u[d] * w11;
		out[1] = this.v[a] * w00 + this.v[b] * w10 + this.v[c] * w01 + this.v[d] * w11;
		return true;
	}
}

/** Two frames and a blend weight t in [0, 1] (0 = a, 1 = b). */
export class BlendedWind {
	constructor(
		readonly a: WindField,
		readonly b: WindField = a,
		public t = 0
	) {}

	sample(lon: number, lat: number, out: Float32Array | number[]): boolean {
		if (!this.a.sample(lon, lat, out)) return false;
		if (this.b === this.a || this.t <= 0) return true;
		const u = out[0];
		const v = out[1];
		if (!this.b.sample(lon, lat, out)) return true;
		out[0] = u + (out[0] - u) * this.t;
		out[1] = v + (out[1] - v) * this.t;
		return true;
	}
}

export function rangeOf(meta: WindMeta, valid: string, level: string): Range {
	const r = (meta.frames as Record<string, Record<string, Range> | undefined>)[valid]?.[level];
	if (!r) throw new Error(`no wind range for ${valid} ${level}`);
	return r;
}

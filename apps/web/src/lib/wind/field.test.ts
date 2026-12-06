import { describe, expect, it } from 'vitest';
import { BlendedWind, WindField, type GridGeom } from './field';

const geom: GridGeom = { west: 0, south: 0, east: 2, north: 2, width: 3, height: 3 };
const range = { uMin: -10, uMax: 10, vMin: -10, vMax: 10 };

function rgba(vals: [number, number][]): Uint8Array {
	const a = new Uint8Array(vals.length * 4);
	vals.forEach(([r, g], i) => a.set([r, g, 0, 255], i * 4));
	return a;
}

describe('WindField', () => {
	// 3x3, row 0 = north. u rises with x (0, 127.5, 255 -> -10, 0, 10), v = 255 on top row.
	const px: [number, number][] = [];
	for (let y = 0; y < 3; y++) for (let x = 0; x < 3; x++) px.push([x * 127.5, y === 0 ? 255 : 0]);
	const f = WindField.fromRgba(geom, rgba(px), range);
	const out = [0, 0];

	it('decodes the range', () => {
		expect(f.u[0]).toBeCloseTo(-10);
		expect(f.u[2]).toBeCloseTo(10, 1);
	});
	it('samples grid points exactly, north row first', () => {
		f.sample(2, 2, out); // north-east corner
		expect(out[0]).toBeCloseTo(10, 1);
		expect(out[1]).toBeCloseTo(10);
		f.sample(0, 0, out); // south-west
		expect(out[0]).toBeCloseTo(-10);
		expect(out[1]).toBeCloseTo(-10);
	});
	it('interpolates between points', () => {
		f.sample(0.5, 1, out);
		expect(out[0]).toBeCloseTo(-5, 0);
	});
	it('is outside beyond the grid', () => {
		expect(f.sample(3, 1, out)).toBe(false);
		expect(f.sample(1, 3, out)).toBe(false);
	});
	it('wraps longitude on a global grid', () => {
		const g: GridGeom = { west: -180, south: -90, east: 179, north: 90, width: 360, height: 181 };
		const n = g.width * g.height;
		const u = new Float32Array(n).fill(1);
		const w = new WindField(g, u, new Float32Array(n));
		expect(w.wraps).toBe(true);
		expect(w.sample(179.5, 0, out)).toBe(true);
		expect(w.sample(-181, 0, out)).toBe(true);
		expect(out[0]).toBeCloseTo(1);
	});
	it('rejects mismatched sizes', () => {
		expect(() => new WindField(geom, new Float32Array(2), new Float32Array(2))).toThrow();
	});
});

describe('BlendedWind', () => {
	const mk = (val: number) =>
		new WindField(geom, new Float32Array(9).fill(val), new Float32Array(9).fill(-val));
	it('mixes frames by t', () => {
		const w = new BlendedWind(mk(0), mk(10), 0.25);
		const out = [0, 0];
		w.sample(1, 1, out);
		expect(out[0]).toBeCloseTo(2.5);
		expect(out[1]).toBeCloseTo(-2.5);
	});
});

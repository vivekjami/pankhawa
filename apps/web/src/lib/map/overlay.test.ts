import { describe, expect, it } from 'vitest';
import { corners, mercatorRows, ramp } from './overlay';

describe('overlay', () => {
	it('spaces rows evenly in Mercator, so they bunch toward the equator in latitude', () => {
		const lats = mercatorRows(0, 60, 4);
		expect(lats[0]).toBeLessThan(60);
		expect(lats[3]).toBeGreaterThan(0);
		for (let i = 1; i < lats.length; i++) expect(lats[i]).toBeLessThan(lats[i - 1]);
		// equal Mercator steps cover more latitude near the equator
		expect(lats[2] - lats[3]).toBeGreaterThan(lats[0] - lats[1]);
	});

	it('clamps to the Mercator limit', () => {
		const c = corners({ west: -180, south: -90, east: 180, north: 90 });
		expect(c[0]).toEqual([-180, 85]);
		expect(c[2]).toEqual([180, -85]);
	});

	it('interpolates a colour ramp and clamps its ends', () => {
		const r = ramp([
			[0, 0, 0, 0, 0],
			[10, 100, 200, 50, 250]
		]);
		const out = new Uint8ClampedArray(4);
		r(5, out);
		expect([...out]).toEqual([50, 100, 25, 125]);
		r(-3, out);
		expect([...out]).toEqual([0, 0, 0, 0]);
		r(99, out);
		expect([...out]).toEqual([100, 200, 50, 250]);
	});
});

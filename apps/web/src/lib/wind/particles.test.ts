import { describe, expect, it } from 'vitest';
import { BlendedWind, WindField } from './field';
import { Particles, pickTier, speedColor } from './particles';

const geom = { west: -180, south: -90, east: 179, north: 90, width: 360, height: 181 };
const n = geom.width * geom.height;
const wind = (u: number, v: number) =>
	new BlendedWind(new WindField(geom, new Float32Array(n).fill(u), new Float32Array(n).fill(v)));

describe('Particles', () => {
	it('moves east with a westerly wind', () => {
		const p = new Particles(1, () => 0.5, [0, 0, 10, 10]);
		const lon0 = p.lon[0];
		p.age[0] = 0;
		p.step(wind(10, 0), 1, 3600); // 10 m/s for 1 simulated hour = 36 km
		expect(p.lon[0]).toBeGreaterThan(lon0);
		expect(p.lat[0]).toBeCloseTo(5, 3);
		expect(p.speed[0]).toBeCloseTo(10);
	});
	it('moves north with a southerly wind by the right distance', () => {
		const p = new Particles(1, () => 0.5, [0, 0, 10, 10]);
		p.age[0] = 0;
		p.step(wind(0, 11.132), 1, 10_000); // 111.32 km = 1 degree
		expect(p.lat[0]).toBeCloseTo(6, 2);
	});
	it('respawns old particles', () => {
		const p = new Particles(1, () => 0.5, [0, 0, 10, 10], 5);
		p.age[0] = 5;
		p.step(wind(0, 0), 1, 1);
		expect(p.age[0]).toBe(0);
	});
	it('wraps longitude', () => {
		const p = new Particles(1, () => 0.5, [179.9, 0, 179.9, 0]);
		p.age[0] = 0;
		p.step(wind(100, 0), 1, 3600);
		expect(p.lon[0]).toBeLessThan(0);
	});
});

describe('tiers and colour', () => {
	it('picks tiers', () => {
		expect(pickTier({ width: 1400 })).toBe('desktop');
		expect(pickTier({ width: 390 })).toBe('mobile');
		expect(pickTier({ width: 1400, saveData: true })).toBe('low');
		expect(pickTier({ width: 390, memory: 2 })).toBe('low');
	});
	it('ramps from cyan to near white', () => {
		expect(speedColor(0)).toBe('rgb(92,225,230)');
		expect(speedColor(99)).toBe('rgb(232,253,255)');
	});
});

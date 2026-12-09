import { describe, expect, it } from 'vitest';
import type { Sightings } from '$lib/data/types';
import { moonPhaseName, nearbyMigrants, tonight, windSummary } from './tonight';

describe('windSummary', () => {
	it('names where the wind comes FROM', () => {
		expect(windSummary(0, -10).from).toBe('N'); // blowing south, from the north
		expect(windSummary(-10, 0).from).toBe('E'); // blowing west, from the east
		expect(windSummary(10, 10).from).toBe('SW');
	});
	it('converts to km/h', () => {
		expect(windSummary(10, 0).kmh).toBe(36);
	});
});

describe('moon', () => {
	it('names phases', () => {
		expect(moonPhaseName(0)).toBe('New moon');
		expect(moonPhaseName(0.5)).toBe('Full moon');
		expect(moonPhaseName(0.99)).toBe('New moon');
	});
});

describe('tonight', () => {
	it('has sunset in the evening in Pune', () => {
		const t = tonight(18.52, 73.855, new Date('2026-12-06T06:00:00Z'));
		expect(t.sunset).not.toBeNull();
		const ist = (t.sunset!.getUTCHours() * 60 + t.sunset!.getUTCMinutes() + 330) % 1440;
		expect(ist).toBeGreaterThan(17 * 60);
		expect(ist).toBeLessThan(19 * 60);
		expect(t.at.getTime() - t.sunset!.getTime()).toBe(3_600_000);
	});
});

describe('nearbyMigrants', () => {
	const s: Sightings = {
		date: '2026-12-05',
		windowDays: 7,
		grid: 'S05',
		cells: [{ id: '+19.50+073.50', species: 14, top: ['a'] }]
	};
	it('finds its own cell and neighbours within a degree', () => {
		expect(nearbyMigrants(s, 19.6, 73.4)?.species).toBe(14);
		expect(nearbyMigrants(s, 20.3, 73.5)?.species).toBe(14);
	});
	it('is null when far, or outside the grid', () => {
		expect(nearbyMigrants(s, 28, 77)).toBeNull();
		expect(nearbyMigrants(s, 60, 77)).toBeNull();
	});
});

describe('nearbyMigrants names', () => {
	it("passes on eBird's common names from the sightings file", () => {
		const s = {
			date: '2026-12-09',
			windowDays: 7,
			grid: 'S05' as const,
			cells: [{ id: '+19.50+085.50', species: 5, top: ['bkhgul'] as [string] }],
			names: { bkhgul: 'Black-headed Gull' }
		};
		expect(nearbyMigrants(s, 19.6, 85.4)?.names.bkhgul).toBe('Black-headed Gull');
		expect(nearbyMigrants({ ...s, names: undefined }, 19.6, 85.4)?.names).toEqual({});
	});
});

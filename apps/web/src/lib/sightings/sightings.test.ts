import { describe, expect, it } from 'vitest';
import { toGeoJSON } from './sightings';
import type { Sightings } from '$lib/data/types';

const s: Sightings = {
	date: '2026-12-05',
	windowDays: 7,
	grid: 'S05',
	cells: [{ id: '+19.50+073.50', species: 14, top: ['a', 'b'] }]
};

describe('toGeoJSON', () => {
	it('puts each cell at its grid point as [lon, lat]', () => {
		const f = toGeoJSON(s).features[0];
		expect(f.geometry.coordinates).toEqual([73.5, 19.5]);
		expect(f.properties).toEqual({ species: 14, top: 'a,b' });
	});
	it('is empty for no cells', () => {
		expect(toGeoJSON({ ...s, cells: [] }).features).toEqual([]);
	});
});

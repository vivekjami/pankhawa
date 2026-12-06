import { describe, expect, it } from 'vitest';
import { nearestPlace, searchPlaces, type Place } from './places';

const all: Place[] = [
	{ id: 1, name: 'Pune', hi: 'पुणे', lat: 18.52, lon: 73.86, kind: 'city' },
	{ id: 2, name: 'Bharatpur', lat: 27.22, lon: 77.49, kind: 'site' },
	{ id: 3, name: 'Punalur', lat: 9.02, lon: 76.93, kind: 'town' },
	{ id: 4, name: 'Shirpur', lat: 21.35, lon: 74.88, kind: 'town' }
];

describe('places', () => {
	it('puts prefix matches first and needs two letters', () => {
		expect(searchPlaces(all, 'p')).toEqual([]);
		expect(searchPlaces(all, 'pu').map((p) => p.name)).toEqual([
			'Pune',
			'Punalur',
			'Bharatpur',
			'Shirpur'
		]);
		expect(searchPlaces(all, 'pur').map((p) => p.name)).toEqual(['Bharatpur', 'Shirpur']);
		expect(searchPlaces(all, 'पुणे')[0].name).toBe('Pune');
	});

	it('names a point only when a place is close', () => {
		expect(nearestPlace(all, 18.6, 73.9)?.name).toBe('Pune');
		expect(nearestPlace(all, 14, 90)).toBeNull();
	});
});

import { describe, expect, it } from 'vitest';
import { km, positionAt, type Track } from './tracks';

const H = 3_600_000;
const track: Track = {
	info: {
		study: 's',
		individual: 'b1',
		species: 'bahgoo',
		start: '2026-11-01T00:00:00Z',
		end: '2026-11-01T03:00:00Z',
		distanceKm: 0,
		display: 'coarse',
		credit: 'test',
		file: 's/b1.fgb'
	},
	name: 'Bar-headed Goose',
	coords: [
		[70, 20],
		[71, 20],
		[71, 22]
	],
	// 1 h for the first leg, 2 h for the second
	times: [0, H, 3 * H]
};

describe('tracks', () => {
	it('places the head by time, not by point count', () => {
		expect(positionAt(track, 0)).toEqual([70, 20]);
		expect(positionAt(track, 1)).toEqual([71, 22]);
		// a third of the way in time is the end of the first leg
		const p = positionAt(track, 1 / 3);
		expect(p[0]).toBeCloseTo(71);
		expect(p[1]).toBeCloseTo(20);
		// two thirds is halfway up the second leg
		expect(positionAt(track, 2 / 3)[1]).toBeCloseTo(21);
	});

	it('clamps outside 0-1', () => {
		expect(positionAt(track, -1)).toEqual([70, 20]);
		expect(positionAt(track, 2)).toEqual([71, 22]);
	});

	it('measures distance in km', () => {
		expect(km([70, 20], [70, 21])).toBeCloseTo(111.2, 0);
		expect(km([70, 60], [72, 60])).toBeCloseTo(111.2, 0);
	});
});

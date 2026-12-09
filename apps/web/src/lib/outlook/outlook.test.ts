import { describe, expect, it } from 'vitest';
import type { OutlookMeta } from '$lib/data/types';
import { decodeOutlook, nightFor, outlookAt, outlookWording, reasonText } from './outlook';

const meta: OutlookMeta = {
	run: 'gfs-20261206T00Z',
	modelVersion: 'test',
	generatedAt: '2026-12-06T04:40:00Z',
	grid: { name: 'O25', west: 55, south: 5, east: 55.25, north: 5.25, width: 2, height: 2 },
	nights: [
		{ n: 1, night: '2026-12-06', file: 'night1.png' },
		{ n: 2, night: '2026-12-07', file: 'night2.png' },
		{ n: 3, night: '2026-12-08', file: 'night3.png' }
	],
	encoding: { intensityRange: [-2, 2], noData: 255, ratings: ['Low', 'Normal', 'Good', 'Big'] }
};

// row 0 is north: NW = big, NE = no data, SW = neutral, SE = transparent
const px = new Uint8Array([250, 250, 3, 255, 255, 0, 0, 0, 125, 0, 1, 255, 10, 10, 0, 0]);

describe('outlook', () => {
	it('decodes intensity, confidence and rating, and masks no-data', () => {
		const o = decodeOutlook(px, meta, 2);
		expect(o.night).toBe('2026-12-07');
		expect(o.intensity[0]).toBeCloseTo(2);
		expect(o.confidence[0]).toBeCloseTo(1);
		expect(o.rating[0]).toBe(3);
		expect(Number.isNaN(o.intensity[1])).toBe(true);
		expect(o.intensity[2]).toBeCloseTo(0);
		expect(Number.isNaN(o.intensity[3])).toBe(true);
	});

	it('reads the nearest cell', () => {
		const o = decodeOutlook(px, meta, 1);
		expect(outlookAt(o, 55, 5.25)?.rating).toBe('Big');
		expect(outlookAt(o, 55.01, 5.01)?.rating).toBe('Normal');
		expect(outlookAt(o, 55.25, 5.25)).toBeNull();
		expect(outlookAt(o, 80, 20)).toBeNull();
	});

	it('maps a time to the outlook night, in IST', () => {
		const nights = ['2026-12-06', '2026-12-07', '2026-12-08'];
		// 21:00 IST on the 7th belongs to the night of the 7th
		expect(nightFor(Date.parse('2026-12-07T15:30:00Z'), nights)).toBe('2026-12-07');
		// 03:00 IST on the 8th still belongs to the night of the 7th
		expect(nightFor(Date.parse('2026-12-07T21:30:00Z'), nights)).toBe('2026-12-07');
		expect(nightFor(Date.parse('2026-12-01T00:00:00Z'), nights)).toBe('2026-12-06');
		expect(nightFor(Date.parse('2026-12-20T00:00:00Z'), nights)).toBe('2026-12-08');
		expect(nightFor(0, [])).toBeNull();
	});

	it('words reasons, falling back to the key', () => {
		expect(reasonText('clear_sky')).toBe('Clear skies');
		expect(reasonText('new_reason')).toBe('new reason');
	});
});

describe('outlookWording', () => {
	it('calls weather-rule versions flying conditions and trained ones an outlook', () => {
		expect(outlookWording('outlook-v0.1.0').title).toBe('Flying conditions');
		expect(outlookWording(undefined).title).toBe('Flying conditions');
		expect(outlookWording('outlook-v1.2.0').title).toBe('Migration outlook');
	});
});

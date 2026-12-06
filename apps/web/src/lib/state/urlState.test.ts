import { describe, expect, it } from 'vitest';
import { parseUrlState, serializeUrlState } from './urlState';

const q = (s: string) => parseUrlState(new URLSearchParams(s));

describe('urlState', () => {
	it('defaults when empty', () => {
		expect(q('')).toEqual({
			view: undefined,
			t: undefined,
			lvl: 'sfc',
			layers: ['wind', 'birds', 'outlook', 'tracks']
		});
	});
	it('round-trips', () => {
		const s = {
			view: { lat: 19.076, lon: 72.878, zoom: 5.5 },
			t: '20261206T12Z',
			lvl: 'p850' as const,
			layers: ['wind' as const]
		};
		expect(q(serializeUrlState(s))).toEqual(s);
	});
	it('ignores garbage', () => {
		const s = q('lat=abc&lon=500&z=3&t=tomorrow&lvl=p500&layers=wind,evil');
		expect(s.view).toBeUndefined();
		expect(s.t).toBeUndefined();
		expect(s.lvl).toBe('sfc');
		expect(s.layers).toEqual(['wind']);
	});
	it('needs all of lat, lon, z for a view', () => {
		expect(q('lat=10&lon=20').view).toBeUndefined();
	});
	it('omits defaults when serializing', () => {
		expect(serializeUrlState({ lvl: 'sfc', layers: ['wind', 'birds', 'outlook', 'tracks'] })).toBe(
			''
		);
	});
});

import { describe, expect, it } from 'vitest';
import { bracket, formatValid, nearest, parseValid } from './time';

const frames = ['20261206T00Z', '20261206T06Z', '20261206T12Z'];

describe('time', () => {
	it('round-trips', () => {
		expect(formatValid(parseValid('20261206T18Z'))).toBe('20261206T18Z');
	});
	it('rejects bad input', () => {
		expect(() => parseValid('2026-12-06')).toThrow();
	});
	it('brackets in the middle', () => {
		const b = bracket(frames, parseValid('20261206T09Z'))!;
		expect([b.a, b.b, b.t]).toEqual(['20261206T06Z', '20261206T12Z', 0.5]);
	});
	it('hits a frame exactly', () => {
		const b = bracket(frames, parseValid('20261206T06Z'))!;
		expect([b.a, b.b, b.t]).toEqual(['20261206T06Z', '20261206T12Z', 0]);
	});
	it('clamps outside', () => {
		expect(bracket(frames, 0)).toEqual({ a: frames[0], b: frames[0], t: 0 });
		expect(bracket(frames, Date.now() * 2)!.a).toBe(frames[2]);
		expect(bracket([], 0)).toBeNull();
	});
	it('finds the nearest', () => {
		expect(nearest(frames, parseValid('20261206T10Z'))).toBe('20261206T12Z');
	});
});

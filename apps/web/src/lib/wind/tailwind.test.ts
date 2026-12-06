import { describe, expect, it } from 'vitest';
import { defaultHeading, tail, tailBucket } from './tailwind';

describe('tailwind', () => {
	it('uses south in autumn, north in spring, none otherwise', () => {
		expect(defaultHeading(10)).toEqual([0, -1]);
		expect(defaultHeading(4)).toEqual([0, 1]);
		expect(defaultHeading(1)).toBeNull();
		expect(defaultHeading(7)).toBeNull();
	});
	it('a northerly wind is a tailwind for a southbound bird', () => {
		expect(tail(0, -8, [0, -1])).toBe(8);
		expect(tail(0, 8, [0, -1])).toBe(-8);
	});
	it('buckets at +-3 m/s', () => {
		expect([tailBucket(5), tailBucket(0), tailBucket(-5), tailBucket(3)]).toEqual([2, 1, 0, 1]);
	});
});

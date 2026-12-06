/** Tailwind mode (A§9, P1-WLAYER-03). Phase 1 uses default headings; Phase 2 learns them from tracks. */

export type Heading = readonly [x: number, y: number];

const SOUTH: Heading = [0, -1];
const NORTH: Heading = [0, 1];

/** Month 1-12 -> mean migration heading, or null when migration is low and the toggle is off. */
export function defaultHeading(month: number): Heading | null {
	if (month >= 9 && month <= 11) return SOUTH; // autumn
	if (month >= 3 && month <= 5) return NORTH; // spring
	return null; // Dec-Feb and Jun-Aug
}

/** Wind component along the heading (m/s): positive is a tailwind. */
export function tail(u: number, v: number, h: Heading): number {
	return u * h[0] + v * h[1];
}

export const TAIL_THRESHOLD = 3;

/** 0 = headwind (red), 1 = neutral, 2 = tailwind (green). */
export function tailBucket(t: number): 0 | 1 | 2 {
	return t > TAIL_THRESHOLD ? 2 : t < -TAIL_THRESHOLD ? 0 : 1;
}

export const TAIL_COLORS = ['#f87171', '#c8d3e6', '#4ade80'] as const;
/** Colour-blind pair: blue for tail, orange for head. */
export const TAIL_COLORS_CB = ['#fb923c', '#c8d3e6', '#60a5fa'] as const;

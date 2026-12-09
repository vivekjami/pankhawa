/** "My sky tonight" maths (P1-SKY-02). Pure; runs in the browser, nothing is sent anywhere. */
import * as SunCalc from 'suncalc';
import { parseCellId } from '$lib/data/grids';
import { cellId, S05 } from '$lib/data/grids';
import type { Sightings } from '$lib/data/types';

const POINTS = [
	'N',
	'NNE',
	'NE',
	'ENE',
	'E',
	'ESE',
	'SE',
	'SSE',
	'S',
	'SSW',
	'SW',
	'WSW',
	'W',
	'WNW',
	'NW',
	'NNW'
];

/** Wind u (east) and v (north) in m/s -> speed in km/h and the direction it blows FROM. */
export function windSummary(u: number, v: number): { kmh: number; from: string; fromDeg: number } {
	const speed = Math.hypot(u, v);
	// meteorological: direction the wind comes from, clockwise from north
	const fromDeg = (Math.atan2(-u, -v) * 180) / Math.PI;
	const deg = (fromDeg + 360) % 360;
	return { kmh: Math.round(speed * 3.6), from: POINTS[Math.round(deg / 22.5) % 16], fromDeg: deg };
}

/** Moon phase name from SunCalc's phase value in [0, 1). */
export function moonPhaseName(phase: number): string {
	const names = [
		'New moon',
		'Waxing crescent',
		'First quarter',
		'Waxing gibbous',
		'Full moon',
		'Waning gibbous',
		'Last quarter',
		'Waning crescent'
	];
	return names[Math.round(phase * 8) % 8];
}

export interface Tonight {
	sunset: Date | null;
	/** Time to read the wind at: an hour after sunset, when most night migrants are aloft. */
	at: Date;
	moon: string;
	moonPct: number;
}

export function tonight(lat: number, lon: number, day: Date): Tonight {
	const t = SunCalc.getTimes(day, lat, lon);
	const raw = t.sunset as Date | null; // polar day/night gives an invalid date
	const sunset = raw && !Number.isNaN(raw.getTime()) ? raw : null;
	const at = new Date((sunset ?? new Date(day.getTime())).getTime() + 3_600_000);
	const m = SunCalc.getMoonIllumination(at);
	return { sunset, at, moon: moonPhaseName(m.phase), moonPct: Math.round(m.fraction * 100) };
}

/**
 * Distinct migrant species in the sighting cell containing (lat, lon), or the nearest cell within
 * 1 degree. `names` are eBird's own common names for the named species, when the file has them.
 */
export function nearbyMigrants(
	s: Sightings,
	lat: number,
	lon: number
): { species: number; top: string[]; names: Record<string, string> } | null {
	const id = cellId(S05, lat, lon);
	if (!id) return null;
	const [clat, clon] = parseCellId(id);
	let best: { d: number; species: number; top: string[] } | null = null;
	for (const c of s.cells) {
		const [a, b] = parseCellId(c.id);
		const d = Math.hypot(a - clat, b - clon);
		if (d <= 1.0 && (!best || d < best.d)) best = { d, species: c.species, top: c.top };
	}
	return best && { species: best.species, top: best.top, names: s.names ?? {} };
}

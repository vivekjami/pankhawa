/** City list for search and for naming a tapped point. Loaded on first use (it is ~100 KB). */
export type Place = {
	id: number;
	name: string;
	hi?: string;
	lat: number;
	lon: number;
	kind: string;
};

let cities: Promise<Place[]> | null = null;

export function loadCities(): Promise<Place[]> {
	cities ??= import('../../../../../data/reference/cities.json').then((m) => m.default as Place[]);
	return cities;
}

export function searchPlaces(all: Place[], query: string, limit = 6): Place[] {
	const q = query.trim().toLowerCase();
	if (q.length < 2) return [];
	const starts: Place[] = [];
	const contains: Place[] = [];
	for (const c of all) {
		const n = c.name.toLowerCase();
		if (n.startsWith(q) || (c.hi ?? '').startsWith(query.trim())) starts.push(c);
		else if (n.includes(q) || (c.hi ?? '').includes(query.trim())) contains.push(c);
		if (starts.length >= limit) break;
	}
	return [...starts, ...contains].slice(0, limit);
}

/** Nearest listed place within `maxKm`, for a friendly name on a tapped point. */
export function nearestPlace(all: Place[], lat: number, lon: number, maxKm = 60): Place | null {
	let best: Place | null = null;
	let bestD = Infinity;
	const cos = Math.cos((lat * Math.PI) / 180);
	for (const c of all) {
		const d = Math.hypot(c.lat - lat, (c.lon - lon) * cos) * 111;
		if (d < bestD) {
			bestD = d;
			best = c;
		}
	}
	return bestD <= maxKm ? best : null;
}

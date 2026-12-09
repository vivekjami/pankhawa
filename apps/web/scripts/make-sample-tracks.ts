/**
 * Writes SYNTHETIC sample journeys into data/sample/v1/tracks/ so the tracks layer can be seen
 * before any real study is connected (Phase 2, A§6.7). The routes follow the broad, published
 * flyways of each species, but every point is made up. Not real tracking data.
 *
 * Each file is a FlatGeobuf of Point features in time order, with property `t` (ISO UTC). This
 * per-point layout is PROPOSED: A§12.2 says one FlatGeobuf per individual but gives no fields.
 *
 *   pnpm tsx scripts/make-sample-tracks.ts
 */
import { mkdirSync, writeFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { geojson } from 'flatgeobuf';
import type { TracksIndex } from '../src/lib/data/types';

const OUT = fileURLToPath(new URL('../../../data/sample/v1/tracks/', import.meta.url));
const CREDIT = 'Synthetic sample track, not real data';

type Stop = [lon: number, lat: number, isoDate: string];
const journeys: { individual: string; species: string; stops: Stop[] }[] = [
	{
		// Amur Falcon: roost in Nagaland, across India, over the Arabian Sea to East Africa
		individual: 'sample-falcon-1',
		species: 'amufal1',
		stops: [
			[94.25, 26.2, '2026-11-18T06:00:00Z'],
			[88.5, 23.6, '2026-11-20T12:00:00Z'],
			[80.5, 21.0, '2026-11-22T18:00:00Z'],
			[74.0, 18.3, '2026-11-24T06:00:00Z'],
			[67.0, 14.5, '2026-11-25T06:00:00Z'],
			[58.5, 10.5, '2026-11-26T12:00:00Z'],
			[50.0, 6.0, '2026-11-28T00:00:00Z'],
			[42.5, -1.5, '2026-12-01T12:00:00Z'],
			[37.0, -8.5, '2026-12-05T18:00:00Z']
		]
	},
	{
		// Bar-headed Goose: Mongolia, over the Tibetan plateau and the Himalaya, to Bharatpur
		individual: 'sample-goose-1',
		species: 'bahgoo',
		stops: [
			[100.5, 47.0, '2026-10-20T00:00:00Z'],
			[97.5, 40.5, '2026-10-28T00:00:00Z'],
			[91.5, 30.8, '2026-11-08T00:00:00Z'],
			[88.2, 27.6, '2026-11-15T00:00:00Z'],
			[85.0, 25.6, '2026-11-20T00:00:00Z'],
			[80.2, 26.4, '2026-11-28T00:00:00Z'],
			[77.5, 27.2, '2026-12-05T12:00:00Z']
		]
	},
	{
		// Demoiselle Crane: Kazakhstan, through Afghanistan and Pakistan, to Khichan in Rajasthan
		individual: 'sample-crane-1',
		species: 'demcra1',
		stops: [
			[68.0, 47.0, '2026-09-25T00:00:00Z'],
			[66.2, 40.2, '2026-10-05T00:00:00Z'],
			[67.2, 34.3, '2026-10-15T00:00:00Z'],
			[69.2, 30.2, '2026-10-22T00:00:00Z'],
			[71.0, 27.4, '2026-10-30T00:00:00Z'],
			[72.8, 27.1, '2026-11-10T00:00:00Z'],
			[72.9, 27.0, '2026-12-05T12:00:00Z']
		]
	}
];

/** Deterministic wobble so the made-up path is not a ruler line. */
function rand(seed: number): () => number {
	let s = seed;
	return () => {
		s = (s * 1664525 + 1013904223) % 4294967296;
		return s / 4294967296;
	};
}

const HOUR = 3_600_000;
const index: TracksIndex = { tracks: [] };
mkdirSync(`${OUT}sample`, { recursive: true });

journeys.forEach((j, k) => {
	const r = rand(k + 7);
	const features: {
		type: 'Feature';
		geometry: { type: 'Point'; coordinates: number[] };
		properties: { t: string };
	}[] = [];
	let km = 0;
	let prev: number[] | null = null;
	for (let s = 0; s < j.stops.length - 1; s++) {
		const [lon0, lat0, t0] = j.stops[s];
		const [lon1, lat1, t1] = j.stops[s + 1];
		const a = Date.parse(t0);
		const b = Date.parse(t1);
		const step = 3 * HOUR; // one point every 3 h keeps the files small
		for (let t = a; t < b; t += step) {
			const f = (t - a) / (b - a);
			const ease = f * f * (3 - 2 * f); // slow at stopovers, fast in between
			const wobble = 0.08 * Math.min(1, Math.hypot(lon1 - lon0, lat1 - lat0) / 3); // none at rest
			const lon = lon0 + (lon1 - lon0) * ease + (r() - 0.5) * wobble;
			const lat = lat0 + (lat1 - lat0) * ease + (r() - 0.5) * wobble;
			const c = [Math.round(lon * 1000) / 1000, Math.round(lat * 1000) / 1000];
			if (prev)
				km +=
					Math.hypot((c[0] - prev[0]) * Math.cos((c[1] * Math.PI) / 180), c[1] - prev[1]) * 111.2;
			prev = c;
			features.push({
				type: 'Feature',
				geometry: { type: 'Point', coordinates: c },
				properties: { t: new Date(t).toISOString() }
			});
		}
	}
	const last = j.stops[j.stops.length - 1];
	features.push({
		type: 'Feature',
		geometry: { type: 'Point', coordinates: [last[0], last[1]] },
		properties: { t: last[2] }
	});
	const file = `sample/${j.individual}.fgb`;
	writeFileSync(
		`${OUT}${file}`,
		geojson.serialize({ type: 'FeatureCollection', features } as never)
	);
	index.tracks.push({
		study: 'sample',
		individual: j.individual,
		species: j.species,
		start: new Date(j.stops[0][2]).toISOString(),
		end: new Date(last[2]).toISOString(),
		distanceKm: Math.round(km),
		display: 'coarse',
		credit: CREDIT,
		file
	});
	console.log(`${file}: ${features.length} points, ${Math.round(km)} km`);
});

writeFileSync(`${OUT}index.json`, JSON.stringify(index, null, 1) + '\n');

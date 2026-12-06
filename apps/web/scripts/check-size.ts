/**
 * Bundle size gate (ARCHITECTURE §11.6). Initial JS budget is 250 KB gzip *excluding* MapLibre,
 * which loads in parallel. MapLibre cannot be split out of the page chunk by name, so we budget
 * the total: MapLibre + pmtiles (~265 KB gzip, measured at 5.x) plus the 250 KB app budget.
 */
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join } from 'node:path';
import { gzipSync } from 'node:zlib';

const MAPLIBRE_GZ = 270_000;
const APP_BUDGET_GZ = 250_000;
const dir = 'build/_app/immutable';

function* walk(d: string): Generator<string> {
	for (const f of readdirSync(d)) {
		const p = join(d, f);
		if (statSync(p).isDirectory()) yield* walk(p);
		else if (p.endsWith('.js')) yield p;
	}
}

let total = 0;
const rows: [number, string][] = [];
for (const f of walk(dir)) {
	const n = gzipSync(readFileSync(f), { level: 9 }).length;
	total += n;
	rows.push([n, f]);
}
rows.sort((a, b) => b[0] - a[0]);
for (const [n, f] of rows.slice(0, 5)) console.log(`${(n / 1000).toFixed(1).padStart(7)} KB  ${f}`);
const limit = MAPLIBRE_GZ + APP_BUDGET_GZ;
console.log(`total JS ${(total / 1000).toFixed(1)} KB gzip, limit ${(limit / 1000).toFixed(0)} KB`);
if (total > limit) {
	console.error('JS bundle is over budget');
	process.exit(1);
}

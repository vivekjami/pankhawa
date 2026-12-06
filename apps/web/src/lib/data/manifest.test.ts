import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';
import { ManifestError, STALE_AFTER_MS, ageHours, isStale, loadManifest } from './manifest';
import type { Manifest } from './types';

const sampleJson = readFileSync(
	fileURLToPath(new URL('../../../../../data/sample/v1/manifest.json', import.meta.url)),
	'utf8'
);
const sample = JSON.parse(sampleJson) as Manifest;
const at = (iso: string) => Date.parse(iso);

function fakeFetch(status: number, body: string): typeof fetch {
	return (async () => new Response(body, { status })) as typeof fetch;
}

describe('loadManifest', () => {
	it('loads and returns the sample manifest', async () => {
		const m = await loadManifest('/sample', fakeFetch(200, sampleJson));
		expect(m.wind.latestRun).toBe(sample.wind.latestRun);
	});
	it('throws on HTTP errors and unknown schema versions', async () => {
		await expect(loadManifest('/x', fakeFetch(404, ''))).rejects.toThrow(ManifestError);
		await expect(loadManifest('/x', fakeFetch(200, '{"schema":2}'))).rejects.toThrow(/unsupported/);
	});
});

describe('isStale', () => {
	const generated = sample.generatedAt;
	it('is fresh within 18 hours', () => {
		expect(isStale(sample, at(generated) + STALE_AFTER_MS)).toBe(false);
	});
	it('is stale after 18 hours', () => {
		expect(isStale(sample, at(generated) + STALE_AFTER_MS + 1)).toBe(true);
	});
	it('is stale whenever the pipeline says so', () => {
		expect(isStale({ ...sample, stale: true }, at(generated))).toBe(true);
	});
	it('reports age in whole hours', () => {
		expect(ageHours(sample, at(generated) + 5.9 * 3_600_000)).toBe(5);
		expect(ageHours(sample, at(generated) - 1000)).toBe(0);
	});
});

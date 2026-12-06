import type { Manifest } from './types';

/** The site shows a "last updated" warning after this long without a new manifest (A§8.3). */
export const STALE_AFTER_MS = 18 * 60 * 60 * 1000;

export class ManifestError extends Error {}

export async function loadManifest(
	dataBase: string,
	fetchFn: typeof fetch = fetch
): Promise<Manifest> {
	const res = await fetchFn(`${dataBase}/v1/manifest.json`, { cache: 'no-cache' });
	if (!res.ok) throw new ManifestError(`manifest.json: HTTP ${res.status}`);
	const m = (await res.json()) as Manifest;
	if (m.schema !== 1) throw new ManifestError(`unsupported manifest schema ${String(m.schema)}`);
	return m;
}

/** Stale if the pipeline said so, or the manifest is older than 18 h (the app checks itself too). */
export function isStale(m: Manifest, now: number = Date.now()): boolean {
	if (m.stale) return true;
	return now - Date.parse(m.generatedAt) > STALE_AFTER_MS;
}

/** Hours since the manifest was generated, rounded down. */
export function ageHours(m: Manifest, now: number = Date.now()): number {
	return Math.max(0, Math.floor((now - Date.parse(m.generatedAt)) / 3_600_000));
}

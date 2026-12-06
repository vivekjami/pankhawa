import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';
import type { Manifest, WindMeta } from './types';

const sample = (path: string) =>
	JSON.parse(
		readFileSync(
			fileURLToPath(new URL(`../../../../../data/sample/v1/${path}`, import.meta.url)),
			'utf8'
		)
	);

describe('generated types match the sample tree', () => {
	it('manifest', () => {
		const m: Manifest = sample('manifest.json');
		expect(m.schema).toBe(1);
		expect(m.wind.levels).toContain('p850');
		expect(m.wind.frames.length).toBeGreaterThan(0);
	});
	it('wind meta covers every manifest frame of its run', () => {
		const m: Manifest = sample('manifest.json');
		const meta: WindMeta = sample(`wind/${m.wind.latestRun}/meta.json`);
		const latest = m.wind.frames.filter((f) => f.run === m.wind.latestRun);
		for (const f of latest) expect(meta.frames[f.valid]?.p850).toBeDefined();
	});
});

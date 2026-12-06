import { sveltekit } from '@sveltejs/kit/vite';
import { fileURLToPath } from 'node:url';
import sirv from 'sirv';
import type { Plugin } from 'vite';
import { defineConfig } from 'vitest/config';

/**
 * Serves data/sample at /sample in `vite dev` and `vite preview`, with HTTP Range support
 * (PMTiles needs it). It is not part of the production build: real data comes from
 * PUBLIC_DATA_BASE (https://data.<domain>).
 */
function sampleData(): Plugin {
	const dir = fileURLToPath(new URL('../../data/sample', import.meta.url));
	const handler = sirv(dir, { dev: true, etag: true });
	const mount = (server: {
		middlewares: { use: (path: string, fn: typeof handler) => void };
	}): void => {
		server.middlewares.use('/sample', handler); // must not return: Vite treats a returned fn as a hook
	};
	return {
		name: 'pankhawa-sample-data',
		configureServer: mount,
		configurePreviewServer: mount
	};
}

export default defineConfig({
	plugins: [sveltekit(), sampleData()],
	test: { include: ['src/**/*.test.ts'] }
});

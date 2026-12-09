import { fileURLToPath } from 'node:url';
import sirv from 'sirv';
import type { Plugin } from 'vite';
import { sveltekit } from '@sveltejs/kit/vite';
import { LegacySvelteKitPWA } from '@vite-pwa/sveltekit/legacy';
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
	plugins: [
		sveltekit(),
		LegacySvelteKitPWA({
			registerType: 'autoUpdate',
			maximumFileSizeToCacheInBytes: 3_000_000,
			manifest: {
				name: 'Pankhawa',
				short_name: 'Pankhawa',
				description: 'Wind and bird migration across India and the Central Asian Flyway',
				theme_color: '#070b14',
				background_color: '#070b14',
				display: 'standalone',
				start_url: '/',
				icons: [
					{ src: '/icon-192.png', sizes: '192x192', type: 'image/png' },
					{ src: '/icon-512.png', sizes: '512x512', type: 'image/png', purpose: 'any maskable' }
				]
			},
			workbox: {
				skipWaiting: true,
				clientsClaim: true,
				globPatterns: ['client/**/*.{js,css,html,woff2,png}'],
				runtimeCaching: [
					{
						// the latest manifest: fresh when online, last copy when offline
						urlPattern: /\/v1\/manifest\.json$/,
						handler: 'NetworkFirst',
						options: { cacheName: 'manifest', networkTimeoutSeconds: 4 }
					},
					{
						// sightings are replaced when a later run the same day finds more
						urlPattern: /\/v1\/sightings\//,
						handler: 'StaleWhileRevalidate',
						options: {
							cacheName: 'sightings',
							expiration: { maxEntries: 8, maxAgeSeconds: 7 * 24 * 3600 }
						}
					},
					{
						// wind frames never change once published
						urlPattern: /\/v1\/wind\//,
						handler: 'CacheFirst',
						options: {
							cacheName: 'frames',
							expiration: { maxEntries: 24, maxAgeSeconds: 7 * 24 * 3600 }
						}
					}
				]
			}
		}),
		sampleData()
	],
	test: { include: ['src/**/*.test.ts'] }
});

import adapter from '@sveltejs/adapter-static';
import { vitePreprocess } from '@sveltejs/vite-plugin-svelte';

// The domain lives in exactly two config values (ARCHITECTURE §4.4): PUBLIC_DATA_BASE here
// (via the CSP below and the data loaders) and PUBLIC_BASE_URL in the pipeline.
const DATA_ORIGIN = process.env.PUBLIC_DATA_BASE?.startsWith('http')
	? new URL(process.env.PUBLIC_DATA_BASE).origin
	: 'https://data.pankhawa.org';

/** @type {import('@sveltejs/kit').Config} */
const config = {
	preprocess: vitePreprocess(),
	kit: {
		adapter: adapter({ pages: 'build', assets: 'build', fallback: undefined, precompress: false }),
		// ARCHITECTURE §13. Hashes are added for the inline script SvelteKit emits per page.
		csp: {
			mode: 'hash',
			directives: {
				'default-src': ['self'],
				'script-src': ['self', 'https://static.cloudflareinsights.com'],
				'img-src': ['self', 'data:', 'blob:', DATA_ORIGIN],
				'connect-src': ['self', DATA_ORIGIN, 'https://cloudflareinsights.com'],
				'worker-src': ['self', 'blob:'],
				'style-src': ['self', 'unsafe-inline']
			}
		}
	}
};

export default config;

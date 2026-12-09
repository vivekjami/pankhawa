<script lang="ts">
	import '@fontsource-variable/inter';
	import '@fontsource-variable/space-grotesk';
	import '@fontsource-variable/noto-sans-devanagari';
	import '$lib/tokens.css';
	import type { Snippet } from 'svelte';
	import { onMount } from 'svelte';
	import { dev } from '$app/environment';
	import { env } from '$env/dynamic/public';
	import { manifestState } from '$lib/state/manifest.svelte';
	import StaleBanner from '$lib/ui/StaleBanner.svelte';
	import TopBar from '$lib/ui/TopBar.svelte';

	let { children }: { children: Snippet } = $props();

	onMount(() => {
		// offline support: caches the app shell, the latest manifest and recent wind frames
		let checkSw: (() => void) | null = null;
		if (!dev && 'serviceWorker' in navigator) {
			// A new deploy installs a new worker, which takes over at once (skipWaiting +
			// clientsClaim). Reload then, so the page never keeps running the old build. Not on the
			// very first install: there was no old build.
			const hadController = !!navigator.serviceWorker.controller;
			let reloaded = false;
			navigator.serviceWorker.addEventListener('controllerchange', () => {
				if (!hadController || reloaded) return;
				reloaded = true;
				location.reload();
			});
			navigator.serviceWorker
				.register('/sw.js')
				.then((reg) => {
					checkSw = () => void reg.update().catch(() => {});
					checkSw();
				})
				.catch((e) => console.warn('no offline mode', e));
		}
		manifestState.load();
		// re-check now and then so a long-open tab notices stale data and new deploys
		const id = setInterval(() => manifestState.load(), 5 * 60 * 1000);
		const swId = setInterval(() => checkSw?.(), 60 * 60 * 1000);
		const onVisible = () => {
			if (document.visibilityState === 'visible') checkSw?.();
		};
		document.addEventListener('visibilitychange', onVisible);
		return () => {
			clearInterval(id);
			clearInterval(swId);
			document.removeEventListener('visibilitychange', onVisible);
		};
	});
</script>

<svelte:head>
	{#if env.PUBLIC_CF_ANALYTICS_TOKEN}
		<!-- Cloudflare Web Analytics: cookie-free, no personal data (ARCHITECTURE §13) -->
		<script
			defer
			src="https://static.cloudflareinsights.com/beacon.min.js"
			data-cf-beacon={JSON.stringify({ token: env.PUBLIC_CF_ANALYTICS_TOKEN })}
		></script>
	{/if}
</svelte:head>

<a class="skip" href="#main">Skip to content</a>
<TopBar />
<StaleBanner />
<main id="main">
	{@render children()}
</main>

<style>
	:global(html, body) {
		margin: 0;
		height: 100%;
		background: var(--night);
		color: var(--text);
		font-family: var(--font-ui);
	}
	:global(body) {
		overflow-x: hidden;
	}
	main {
		position: relative;
		min-height: 100%;
	}
	.skip {
		position: absolute;
		z-index: 100;
		left: 0.5rem;
		top: -3rem;
		padding: 0.5rem 0.8rem;
		background: var(--text);
		color: var(--night);
		border-radius: var(--radius);
	}
	.skip:focus {
		top: 0.5rem;
	}
</style>

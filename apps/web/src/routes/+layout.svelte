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
		if (!dev && 'serviceWorker' in navigator) {
			navigator.serviceWorker.register('/sw.js').catch((e) => console.warn('no offline mode', e));
		}
		manifestState.load();
		// re-check now and then so a long-open tab notices stale data
		const id = setInterval(() => manifestState.load(), 5 * 60 * 1000);
		return () => clearInterval(id);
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

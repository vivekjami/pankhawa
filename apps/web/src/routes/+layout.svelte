<script lang="ts">
	import '@fontsource-variable/inter';
	import '@fontsource-variable/space-grotesk';
	import '@fontsource-variable/noto-sans-devanagari';
	import '$lib/tokens.css';
	import type { Snippet } from 'svelte';
	import { onMount } from 'svelte';
	import { manifestState } from '$lib/state/manifest.svelte';
	import StaleBanner from '$lib/ui/StaleBanner.svelte';
	import TopBar from '$lib/ui/TopBar.svelte';

	let { children }: { children: Snippet } = $props();

	onMount(() => {
		manifestState.load();
		// re-check now and then so a long-open tab notices stale data
		const id = setInterval(() => manifestState.load(), 5 * 60 * 1000);
		return () => clearInterval(id);
	});
</script>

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

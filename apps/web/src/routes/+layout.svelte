<script lang="ts">
	import '$lib/tokens.css';
	import type { Snippet } from 'svelte';

	let { children }: { children: Snippet } = $props();
</script>

{@render children()}

<style>
	:global(html, body) {
		margin: 0;
		min-height: 100%;
		background: var(--night);
		color: var(--text);
		font-family: var(--font-ui);
	}
</style>

<script lang="ts">
	import { manifestState } from '$lib/state/manifest.svelte';
</script>

{#if manifestState.stale}
	<div class="stale" role="status">
		<strong>Data last updated {manifestState.age} hours ago.</strong>
		The update pipeline may be paused. You are seeing the latest data available.
	</div>
{/if}

<style>
	.stale {
		position: absolute;
		z-index: 25;
		top: 3.4rem;
		left: 50%;
		transform: translateX(-50%);
		max-width: min(92vw, 36rem);
		padding: 0.5rem 0.9rem;
		border-radius: var(--radius);
		background: rgba(20, 28, 46, 0.92);
		border: 1px solid var(--terrain-line);
		color: var(--text);
		font-size: 0.85rem;
		line-height: 1.35;
		backdrop-filter: blur(16px);
	}
</style>

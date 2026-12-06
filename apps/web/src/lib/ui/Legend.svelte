<script lang="ts">
	import { layerState } from '$lib/state/layers.svelte';
	/** Cyan always means air, amber always means birds (A§11.7). */
</script>

<section class="legend" aria-label="Map legend">
	<div class="row">
		<span class="swatch wind" aria-hidden="true"></span>
		<span>Wind <span class="dim">slow → fast</span></span>
	</div>
	{#if layerState.tailwind}
		<div class="row">
			<span class="swatch tailw" aria-hidden="true"></span>
			<span>
				{layerState.colorBlind ? 'Blue helps, orange hinders' : 'Green helps, red hinders'}
				<span class="dim">migrating birds (±3 m/s)</span>
			</span>
		</div>
	{/if}
	<div class="row">
		<span class="swatch bird" aria-hidden="true"></span>
		<span>Recent bird sightings</span>
	</div>
</section>

<style>
	.legend {
		position: absolute;
		z-index: 10;
		left: 0.75rem;
		bottom: 1.75rem;
		display: grid;
		gap: 0.35rem;
		padding: 0.6rem 0.8rem;
		border-radius: var(--radius);
		background: var(--glass);
		backdrop-filter: blur(16px);
		color: var(--text);
		font-size: 0.8rem;
	}
	.row {
		display: flex;
		align-items: center;
		gap: 0.55rem;
	}
	.dim {
		color: var(--text-2);
	}
	.swatch {
		display: inline-block;
		flex: none;
	}
	.wind {
		width: 2.2rem;
		height: 0.3rem;
		border-radius: 0.15rem;
		background: linear-gradient(90deg, var(--wind-slow), var(--wind-fast));
	}
	.bird {
		width: 0.7rem;
		height: 0.7rem;
		margin: 0 0.75rem 0 0.75rem;
		border-radius: 50%;
		background: var(--bird-light);
		box-shadow: 0 0 0.5rem var(--bird-heavy);
	}
	.swatch.tailw {
		background: linear-gradient(90deg, #f87171, #c8d3e6, #4ade80);
	}
</style>

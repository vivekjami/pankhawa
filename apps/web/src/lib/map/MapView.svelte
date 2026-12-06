<script lang="ts">
	import 'maplibre-gl/dist/maplibre-gl.css';
	import { onMount } from 'svelte';
	import type { Map } from 'maplibre-gl';
	import { DATA_BASE } from '$lib/config';
	import { createMap, type View } from './createMap';

	let { onready, view, animate }: { onready?: (map: Map) => void; view?: View; animate?: boolean } =
		$props();

	let container: HTMLDivElement;

	onMount(() => {
		const map = createMap({ container, dataBase: DATA_BASE, view, animate });
		map.once('load', () => onready?.(map));
		(window as unknown as { __map?: Map }).__map = map; // for tests and debugging
		return () => map.remove();
	});
</script>

<div
	bind:this={container}
	class="map opening"
	role="application"
	aria-label="Map of South Asia"
></div>

<style>
	.map {
		position: absolute;
		inset: 0;
		background: var(--night);
		transition: opacity 1.2s ease-out;
	}
	.map.opening {
		opacity: 0;
	}
	/* MapLibre's attribution control, recoloured to the night palette */
	.map :global(.maplibregl-ctrl-attrib) {
		background: var(--glass);
		color: var(--text-2);
		backdrop-filter: blur(16px);
		border-radius: var(--radius);
	}
	.map :global(.maplibregl-ctrl-attrib a) {
		color: var(--text-2);
	}
	.map :global(.maplibregl-ctrl-attrib-button) {
		background-color: transparent;
		filter: invert(0.6);
	}
	@media (prefers-reduced-motion: reduce) {
		.map {
			transition: none;
		}
	}
</style>

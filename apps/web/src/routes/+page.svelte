<script lang="ts">
	import MapView from '$lib/map/MapView.svelte';
	import Legend from '$lib/ui/Legend.svelte';
	import { parseUrlState, serializeUrlState } from '$lib/state/urlState';
	import { replaceState } from '$app/navigation';
	import { page } from '$app/state';
	import type { Map } from 'maplibre-gl';

	// Read once: a copied URL restores the exact view (A§11.4).
	const initial = parseUrlState(new URLSearchParams(page.url.search));

	function sync(map: Map) {
		map.on('moveend', () => {
			const c = map.getCenter();
			const q = serializeUrlState({
				view: { lat: c.lat, lon: c.lng, zoom: map.getZoom() },
				t: initial.t,
				lvl: initial.lvl,
				layers: initial.layers
			});
			// eslint-disable-next-line svelte/no-navigation-without-resolve -- same-page query update
			replaceState(q ? `?${q}` : page.url.pathname, {});
		});
	}
</script>

<svelte:head>
	<title>Pankhawa — wings on the wind</title>
	<meta
		name="description"
		content="A free, open-source, ad-free map of how wind drives bird migration across India and the Central Asian Flyway."
	/>
</svelte:head>

<div class="stage">
	<MapView view={initial.view} onready={sync} />
	<Legend />
</div>

<style>
	.stage {
		position: fixed;
		inset: 0;
	}
</style>

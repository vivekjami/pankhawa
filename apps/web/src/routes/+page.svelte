<script lang="ts">
	import MapView from '$lib/map/MapView.svelte';
	import Legend from '$lib/ui/Legend.svelte';
	import { parseUrlState, serializeUrlState } from '$lib/state/urlState';
	import { replaceState } from '$app/navigation';
	import { page } from '$app/state';
	import { browser } from '$app/environment';
	import type { Map } from 'maplibre-gl';
	import { DATA_BASE } from '$lib/config';
	import { manifestState } from '$lib/state/manifest.svelte';
	import { timeState } from '$lib/state/time.svelte';
	import TimeScrubber from '$lib/ui/TimeScrubber.svelte';
	import { WindLayer } from '$lib/wind/WindLayer';
	import { WindController } from '$lib/wind/controller';
	import { pickTier } from '$lib/wind/particles';

	let controller = $state<WindController | null>(null);

	// Read once: a copied URL restores the exact view (A§11.4).
	const initial = parseUrlState(new URLSearchParams(browser ? page.url.search : ''));

	function start(map: Map) {
		sync(map);
		const nav = navigator as Navigator & {
			deviceMemory?: number;
			connection?: { saveData?: boolean };
		};
		const layer = new WindLayer(
			map,
			pickTier({
				width: window.innerWidth,
				saveData: nav.connection?.saveData,
				cores: nav.hardwareConcurrency,
				memory: nav.deviceMemory
			})
		);
		const m = manifestState.manifest;
		if (m) controller = new WindController(map, layer, DATA_BASE, m);
		else {
			const stop = $effect.root(() => {
				$effect(() => {
					if (manifestState.manifest && !controller) {
						controller = new WindController(map, layer, DATA_BASE, manifestState.manifest);
						stop();
					}
				});
			});
		}
	}

	// the first time is set from the manifest, preferring the URL's t
	$effect(() => {
		const m = manifestState.manifest;
		if (m && !timeState.ms) {
			timeState.setRange(
				m.wind.frames.map((f) => f.valid),
				initial.t
			);
		}
	});
	$effect(() => controller?.setTime(timeState.ms));
	$effect(() => controller?.setLevel(timeState.level));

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
	<MapView view={initial.view} onready={start} />
	<TimeScrubber />
	<Legend />
</div>

<style>
	.stage {
		position: fixed;
		inset: 0;
	}
</style>

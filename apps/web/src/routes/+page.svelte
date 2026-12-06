<script lang="ts">
	import MapView from '$lib/map/MapView.svelte';
	import Legend from '$lib/ui/Legend.svelte';
	import { parseUrlState, serializeUrlState, type Level } from '$lib/state/urlState';
	import { replaceState } from '$app/navigation';
	import { page } from '$app/state';
	import { browser } from '$app/environment';
	import type { Map } from 'maplibre-gl';
	import { DATA_BASE } from '$lib/config';
	import { manifestState } from '$lib/state/manifest.svelte';
	import { timeState } from '$lib/state/time.svelte';
	import { layerState } from '$lib/state/layers.svelte';
	import LayerToggles from '$lib/ui/LayerToggles.svelte';
	import {
		enablePopup,
		loadSightings,
		pulse,
		setSightingsVisible,
		showSightings
	} from '$lib/sightings/sightings';
	import { formatValid } from '$lib/wind/time';
	import SkyPanel from '$lib/ui/SkyPanel.svelte';
	import { defaultHeading } from '$lib/wind/tailwind';
	import TimeScrubber from '$lib/ui/TimeScrubber.svelte';
	import { WindLayer } from '$lib/wind/WindLayer';
	import { WindController } from '$lib/wind/controller';
	import { pickTier } from '$lib/wind/particles';

	let controller = $state<WindController | null>(null);
	let mapRef = $state<Map | null>(null);
	let popupOn = false;
	let windLayer = $state<WindLayer | null>(null);

	// Read once: a copied URL restores the exact view (A§11.4).
	const initial = parseUrlState(new URLSearchParams(browser ? page.url.search : ''));

	function start(map: Map) {
		sync(map);
		mapRef = map;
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
		windLayer = layer;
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

	timeState.level = initial.lvl;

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
	layerState.on = initial.layers;
	$effect(() => windLayer?.setVisible(layerState.has('wind')));
	$effect(() => {
		const month = timeState.ms ? new Date(timeState.ms).getUTCMonth() + 1 : 0;
		const h = layerState.tailwind && month ? defaultHeading(month) : null;
		windLayer?.setTailwind(h, layerState.colorBlind);
	});
	$effect(() => {
		const map = mapRef;
		const latest = manifestState.manifest?.sightings?.latest;
		if (!map || !latest) return;
		loadSightings(DATA_BASE, latest)
			.then((d) => {
				showSightings(map, d);
				if (!popupOn) {
					popupOn = true;
					enablePopup(map);
					pulse(map);
				}
				setSightingsVisible(map, layerState.has('birds'));
			})
			.catch((e) => console.warn('sightings failed', e));
	});
	$effect(() => {
		if (mapRef) setSightingsVisible(mapRef, layerState.has('birds'));
	});
	$effect(() => controller?.setTime(timeState.ms));
	$effect(() => controller?.setLevel(timeState.level));

	function writeUrl(map: Map) {
		const c = map.getCenter();
		const q = serializeUrlState({
			view: { lat: c.lat, lon: c.lng, zoom: map.getZoom() },
			t: timeState.ms ? formatValid(timeState.ms) : initial.t,
			lvl: timeState.level as Level,
			layers: layerState.on
		});
		// eslint-disable-next-line svelte/no-navigation-without-resolve -- same-page query update
		replaceState(q ? `?${q}` : page.url.pathname, {});
	}

	function sync(map: Map) {
		map.on('moveend', () => writeUrl(map));
	}

	// time, level and layers also change the URL, without waiting for the map to move
	let urlTimer: ReturnType<typeof setTimeout> | undefined;
	$effect(() => {
		void [timeState.ms, timeState.level, layerState.on];
		const map = mapRef;
		if (!map) return;
		clearTimeout(urlTimer);
		urlTimer = setTimeout(() => writeUrl(map), 300);
	});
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
	<LayerToggles />
	<SkyPanel onpick={(lat, lon) => mapRef?.flyTo({ center: [lon, lat], zoom: 6 })} />
	<TimeScrubber />
	<Legend />
</div>

<style>
	.stage {
		position: fixed;
		inset: 0;
	}
</style>

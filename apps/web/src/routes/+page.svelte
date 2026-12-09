<script lang="ts">
	import maplibregl, { type Map, type Marker } from 'maplibre-gl';
	import MapView from '$lib/map/MapView.svelte';
	import Legend from '$lib/ui/Legend.svelte';
	import LayerPanel from '$lib/ui/LayerPanel.svelte';
	import PlaceCard from '$lib/ui/PlaceCard.svelte';
	import PlaceSearch from '$lib/ui/PlaceSearch.svelte';
	import TimeBar from '$lib/ui/TimeBar.svelte';
	import { parseUrlState, serializeUrlState, type Level } from '$lib/state/urlState';
	import { replaceState } from '$app/navigation';
	import { page } from '$app/state';
	import { browser } from '$app/environment';
	import { DATA_BASE } from '$lib/config';
	import type { Sightings } from '$lib/data/types';
	import { manifestState } from '$lib/state/manifest.svelte';
	import { timeState } from '$lib/state/time.svelte';
	import { layerState } from '$lib/state/layers.svelte';
	import {
		enablePointer,
		loadSightings,
		pulse,
		setSightingsVisible,
		showSightings
	} from '$lib/sightings/sightings';
	import { formatValid } from '$lib/wind/time';
	import { defaultHeading } from '$lib/wind/tailwind';
	import { WindLayer } from '$lib/wind/WindLayer';
	import { WindController } from '$lib/wind/controller';
	import { HEAT_ID, WindHeat } from '$lib/wind/heat';
	import { pickTier } from '$lib/wind/particles';
	import { nightFor, OutlookLayer } from '$lib/outlook/outlook';
	import { loadCities, nearestPlace } from '$lib/sky/places';
	import { WindArrows } from '$lib/wind/arrows';
	import { loadTrack, loadTracksIndex, TracksLayer, type Track } from '$lib/tracks/tracks';
	import TrackCard from '$lib/ui/TrackCard.svelte';

	/** Overlays sit under coastlines, borders and labels. */
	const UNDER = 'water_coast';

	let controller = $state<WindController | null>(null);
	let mapRef = $state<Map | null>(null);
	let windLayer = $state<WindLayer | null>(null);
	let heat = $state<WindHeat | null>(null);
	let outlook = $state<OutlookLayer | null>(null);
	let sightings = $state<Sightings | null>(null);
	let place = $state<{ name: string; sub?: string; lat: number; lon: number } | null>(null);
	let hint = $state(true);
	let arrows = $state<WindArrows | null>(null);
	let tracksLayer: TracksLayer | null = null;
	let tracks = $state<Track[]>([]);
	let track = $state<Track | null>(null);
	let marker: Marker | null = null;
	let pulsing = false;

	// Read once: a copied URL restores the exact view (A§11.4).
	const initial = parseUrlState(new URLSearchParams(browser ? page.url.search : ''));

	function start(map: Map) {
		map.on('moveend', () => writeUrl(map));
		map.on('click', (e) => {
			// a tagged bird's route or head takes the tap; anywhere else opens the place card
			const t = tracksLayer?.trackAt(e.point);
			if (t && layerState.has('tracks')) selectTrack(t, false);
			else void pickPoint(e.lngLat.lat, e.lngLat.lng);
		});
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
		heat = new WindHeat(map, UNDER);
		arrows = new WindArrows(map);
		setTimeout(() => (hint = false), 9000);
		void showTracks(map);
	}

	// the controller and the outlook need the manifest; it may arrive after the map
	$effect(() => {
		const m = manifestState.manifest;
		const map = mapRef;
		if (!m || !map || !windLayer) return;
		if (!controller) {
			const c = new WindController(map, windLayer, DATA_BASE, m);
			c.onwind = (w) => {
				heat?.set(w);
				arrows?.set(w);
			};
			controller = c;
		}
		if (!outlook && m.outlook)
			outlook = new OutlookLayer(map, DATA_BASE, m.outlook.latestRun, UNDER);
	});

	timeState.level = initial.lvl;
	layerState.on = initial.layers;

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

	$effect(() => {
		const on = layerState.has('wind');
		windLayer?.setVisible(on);
		heat?.setVisible(on);
		arrows?.setVisible(on && layerState.arrows);
	});
	$effect(() => tracksLayer?.setVisible(layerState.has('tracks') && tracks.length > 0));

	/** Tagged-bird journeys; an empty index (no studies yet) shows nothing. */
	async function showTracks(map: Map) {
		try {
			const index = await loadTracksIndex(DATA_BASE);
			if (!index.tracks.length) return;
			const loaded = await Promise.all(index.tracks.map((t) => loadTrack(DATA_BASE, t)));
			tracksLayer = new TracksLayer(map);
			tracksLayer.show(loaded);
			tracks = tracksLayer.tracks;
			map.on('mouseenter', 'tracks-line', () => (map.getCanvas().style.cursor = 'pointer'));
			map.on('mouseleave', 'tracks-line', () => (map.getCanvas().style.cursor = ''));
		} catch (e) {
			console.warn('tracks failed', e);
		}
	}

	function selectTrack(t: Track, fly = true) {
		hint = false;
		place = null;
		marker?.remove();
		track = t;
		if (!layerState.has('tracks')) layerState.toggle('tracks');
		if (fly && mapRef) {
			const b = new maplibregl.LngLatBounds();
			for (const c of t.coords) b.extend(c);
			const narrow = window.innerWidth < 860;
			mapRef.fitBounds(b, {
				padding: narrow
					? { top: 120, bottom: 360, left: 30, right: 30 }
					: { top: 90, bottom: 180, left: 360, right: 300 },
				maxZoom: 6,
				duration: 1800
			});
		}
	}
	$effect(() => {
		const month = timeState.ms ? new Date(timeState.ms).getUTCMonth() + 1 : 0;
		const h = layerState.tailwind && month ? defaultHeading(month) : null;
		windLayer?.setTailwind(h, layerState.colorBlind);
		heat?.setTailwind(h, layerState.colorBlind);
	});

	// outlook: the night that matches the chosen time
	const night = $derived(
		timeState.ms ? nightFor(timeState.ms, manifestState.manifest?.outlook?.nights ?? []) : null
	);
	$effect(() => {
		const o = outlook;
		const n = night;
		const on = layerState.has('outlook');
		if (!o || !n) return;
		if (on)
			o.show(n).then(
				() => o.setVisible(layerState.has('outlook')),
				(e) => console.warn('outlook failed', e)
			);
		else o.setVisible(false);
	});
	// the wind colours step back when the outlook is showing, so both read clearly
	$effect(() => {
		const map = mapRef;
		const dim = layerState.has('outlook') && !!outlook;
		void heat;
		if (map?.getLayer(HEAT_ID)) map.setPaintProperty(HEAT_ID, 'raster-opacity', dim ? 0.5 : 0.75);
	});

	$effect(() => {
		const map = mapRef;
		const latest = manifestState.manifest?.sightings?.latest;
		const version = manifestState.manifest?.generatedAt ?? '';
		if (!map || !latest) return;
		loadSightings(DATA_BASE, latest, version)
			.then((d) => {
				sightings = d;
				showSightings(map, d);
				if (!pulsing) {
					pulsing = true;
					enablePointer(map);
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

	/** A tapped point gets the name of the nearest town, when there is one close by. */
	async function pickPoint(lat: number, lon: number) {
		hint = false;
		track = null;
		place = { name: `${lat.toFixed(2)}°, ${lon.toFixed(2)}°`, lat, lon };
		showMarker(lat, lon);
		const near = nearestPlace(await loadCities(), lat, lon);
		if (near && place?.lat === lat && place.lon === lon)
			place = { name: near.name, sub: 'Near', lat, lon };
	}

	function pickPlace(p: { name: string; lat: number; lon: number }) {
		hint = false;
		track = null;
		place = { ...p, sub: 'Place' };
		showMarker(p.lat, p.lon);
		mapRef?.flyTo({ center: [p.lon, p.lat], zoom: Math.max(mapRef.getZoom(), 6), duration: 1800 });
	}

	function showMarker(lat: number, lon: number) {
		if (!mapRef) return;
		if (!marker) {
			const el = document.createElement('div');
			el.className = 'pin';
			el.innerHTML = '<i></i><i></i><b></b>';
			marker = new maplibregl.Marker({ element: el });
		}
		marker.setLngLat([lon, lat]).addTo(mapRef);
	}

	function closePlace() {
		place = null;
		marker?.remove();
	}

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
	<div class="search-slot">
		<PlaceSearch onpick={pickPlace} />
	</div>
	<LayerPanel hasTracks={tracks.length > 0} />
	{#if place}
		<PlaceCard {place} {controller} {outlook} {sightings} onclose={closePlace} />
	{/if}
	{#if track}
		<TrackCard {track} {controller} onclose={() => (track = null)} />
	{/if}
	{#if hint && !place && !track}
		<p class="hint panel" role="status">
			<span class="tap" aria-hidden="true"></span>
			Tap anywhere to read the wind, the outlook and the birds there
		</p>
	{/if}
	<TimeBar />
	{#if !place && !track}<Legend {tracks} onselect={(t) => selectTrack(t)} />{/if}
</div>

<style>
	.stage {
		position: fixed;
		inset: 0;
	}
	.search-slot {
		position: absolute;
		z-index: 21;
		top: 0.55rem;
		left: 50%;
		translate: -50% 0;
		width: min(28rem, calc(100% - 22rem));
	}
	.hint {
		position: absolute;
		z-index: 9;
		left: 50%;
		top: 4.2rem;
		translate: -50% 0;
		display: flex;
		align-items: center;
		gap: 0.6rem;
		margin: 0;
		padding: 0.55rem 1rem;
		border-radius: 999px;
		font-size: 0.82rem;
		white-space: nowrap;
		animation: rise 0.6s var(--ease) both 1.6s;
	}
	.tap {
		width: 0.6rem;
		height: 0.6rem;
		border-radius: 50%;
		background: var(--wind-slow);
		box-shadow: 0 0 0 0 rgba(92, 225, 230, 0.7);
		animation: ping 1.6s ease-out infinite;
	}
	@keyframes ping {
		to {
			box-shadow: 0 0 0 12px rgba(92, 225, 230, 0);
		}
	}
	/* the selected-point marker: a bright core with two sonar rings */
	.stage :global(.pin) {
		position: relative;
		width: 16px;
		height: 16px;
	}
	.stage :global(.pin b) {
		position: absolute;
		inset: 3px;
		border-radius: 50%;
		background: #fff;
		box-shadow:
			0 0 0 2px var(--wind-slow),
			0 0 16px var(--wind-slow);
	}
	.stage :global(.pin i) {
		position: absolute;
		inset: 0;
		border-radius: 50%;
		border: 2px solid var(--wind-slow);
		animation: sonar 2s ease-out infinite;
	}
	.stage :global(.pin i:nth-child(2)) {
		animation-delay: 1s;
	}
	@keyframes sonar {
		from {
			transform: scale(1);
			opacity: 0.9;
		}
		to {
			transform: scale(3.2);
			opacity: 0;
		}
	}
	@media (max-width: 860px) {
		.search-slot {
			top: 3.6rem;
			left: 0.6rem;
			right: 0.6rem;
			width: auto;
			translate: none;
		}
		.hint {
			top: auto;
			bottom: 11.6rem;
			white-space: normal;
			width: max-content;
			max-width: calc(100% - 2rem);
		}
	}
</style>

<script lang="ts">
	import { onMount } from 'svelte';
	import { layerState } from '$lib/state/layers.svelte';
	import { manifestState } from '$lib/state/manifest.svelte';
	import { timeState } from '$lib/state/time.svelte';
	import { cssGradient, SPEED_STOPS, TAIL_STOPS, TAIL_STOPS_CB } from '$lib/wind/heat';
	import { defaultHeading } from '$lib/wind/tailwind';
	import { nightFor, OUTLOOK_STOPS, outlookWording } from '$lib/outlook/outlook';
	import type { Track } from '$lib/tracks/tracks';

	let { tracks = [], onselect }: { tracks?: Track[]; onselect?: (t: Track) => void } = $props();

	/** Cyan always means air, amber always means birds (A§11.7). */
	let open = $state(true);
	onMount(() => {
		if (matchMedia('(max-width: 640px)').matches) open = false;
	});

	const speed = cssGradient(SPEED_STOPS);
	const outlook = cssGradient(OUTLOOK_STOPS.slice(1));
	const month = $derived(timeState.ms ? new Date(timeState.ms).getUTCMonth() + 1 : 0);
	const tailOn = $derived(layerState.tailwind && month > 0 && defaultHeading(month) !== null);
	const night = $derived(
		timeState.ms ? nightFor(timeState.ms, manifestState.manifest?.outlook?.nights ?? []) : null
	);
	const wording = $derived(outlookWording(manifestState.manifest?.outlook?.modelVersion));
	const nightLabel = $derived(
		night
			? new Intl.DateTimeFormat('en-GB', {
					weekday: 'short',
					day: 'numeric',
					month: 'short',
					timeZone: 'UTC'
				}).format(Date.parse(`${night}T00:00:00Z`))
			: ''
	);
	const kmh = (ms: number) => Math.round(ms * 3.6);
</script>

<section class="legend panel" class:open aria-label="Map legend">
	<button class="head" aria-expanded={open} onclick={() => (open = !open)}>
		<span class="eyebrow">Legend</span>
		<span aria-hidden="true">{open ? '–' : '+'}</span>
	</button>
	{#if open}
		<div class="body">
			{#if layerState.has('wind')}
				<div class="item">
					{#if tailOn}
						<span class="name">Wind for migrants</span>
						<span
							class="bar"
							style:background={cssGradient(layerState.colorBlind ? TAIL_STOPS_CB : TAIL_STOPS)}
						></span>
						<span class="scale"><span>Headwind</span><span>Tailwind</span></span>
					{:else}
						<span class="name">Wind speed <span class="dim">km/h</span></span>
						<span class="bar" style:background={speed}></span>
						<span class="scale">
							{#each [0, 9, 20, 38] as v (v)}<span>{kmh(v)}</span>{/each}
						</span>
					{/if}
				</div>
			{/if}
			{#if layerState.has('outlook') && manifestState.manifest?.outlook}
				<div class="item">
					<span class="name">
						{wording.title} <span class="beta">beta</span>
					</span>
					<span class="bar" style:background={outlook}></span>
					<span class="scale"><span>Normal</span><span>Good</span><span>Big</span></span>
					{#if nightLabel}<span class="dim small">Night of {nightLabel}</span>{/if}
				</div>
			{/if}
			{#if layerState.has('birds') && manifestState.manifest?.sightings}
				<div class="item row">
					<span class="dots" aria-hidden="true"><i></i><i></i><i></i></span>
					<span>
						<span class="name">Sighting hotspots <span class="beta">beta</span></span>
						<span class="dim small">Bigger = more migrant species, last 7 days</span>
					</span>
				</div>
			{/if}
			{#if layerState.has('tracks') && tracks.length}
				<div class="item">
					<span class="name">Tagged birds</span>
					<span class="trackkey" aria-hidden="true"><i></i><b></b></span>
					<span class="dim small">Route brightens toward today; the dot replays the journey.</span>
					<ul class="tracklist">
						{#each tracks as t (t.info.individual)}
							<li><button onclick={() => onselect?.(t)}>{t.name}</button></li>
						{/each}
					</ul>
				</div>
			{/if}
			<p class="hint">Tap anywhere on the map for details.</p>
		</div>
	{/if}
</section>

<style>
	.legend {
		position: absolute;
		z-index: 10;
		left: 0.75rem;
		bottom: 1.6rem;
		width: 14.5rem;
		font-size: 0.8rem;
		animation: rise 0.5s var(--ease) both;
		animation-delay: 0.6s;
	}
	.legend:not(.open) {
		width: auto;
	}
	.head {
		display: flex;
		justify-content: space-between;
		align-items: center;
		gap: 1rem;
		width: 100%;
		min-height: 2.5rem;
		padding: 0 0.9rem;
		border: 0;
		background: transparent;
		color: var(--text-2);
		cursor: pointer;
	}
	.body {
		display: grid;
		gap: 0.8rem;
		padding: 0 0.9rem 0.8rem;
	}
	.item {
		display: grid;
		gap: 0.3rem;
	}
	.item.row {
		display: flex;
		align-items: center;
		gap: 0.7rem;
	}
	.name {
		display: block;
		font-weight: 600;
	}
	.dim {
		color: var(--text-2);
		font-weight: 400;
	}
	.small {
		display: block;
		font-size: 0.72rem;
	}
	.bar {
		display: block;
		height: 0.5rem;
		border-radius: 999px;
		box-shadow: 0 0 0 1px rgba(255, 255, 255, 0.06) inset;
	}
	.scale {
		display: flex;
		justify-content: space-between;
		font-size: 0.68rem;
		color: var(--text-2);
		font-variant-numeric: tabular-nums;
	}
	.beta {
		margin-left: 0.25rem;
		padding: 0 0.35rem;
		border-radius: 999px;
		font-size: 0.62rem;
		font-weight: 600;
		background: rgba(255, 138, 61, 0.18);
		color: #ffb27a;
	}
	.dots {
		display: flex;
		align-items: center;
		gap: 0.2rem;
		flex: none;
	}
	.dots i {
		display: block;
		border-radius: 50%;
		background: var(--bird-light);
		box-shadow: 0 0 8px var(--bird-heavy);
	}
	.dots i:nth-child(1) {
		width: 0.4rem;
		height: 0.4rem;
	}
	.dots i:nth-child(2) {
		width: 0.6rem;
		height: 0.6rem;
	}
	.dots i:nth-child(3) {
		width: 0.85rem;
		height: 0.85rem;
		background: var(--bird-heavy);
	}
	.trackkey {
		position: relative;
		display: block;
		height: 0.7rem;
	}
	.trackkey i {
		position: absolute;
		left: 0;
		right: 0.5rem;
		top: 0.28rem;
		height: 0.15rem;
		border-radius: 999px;
		background: linear-gradient(90deg, rgba(255, 179, 71, 0.05), rgba(255, 200, 120, 0.9));
	}
	.trackkey b {
		position: absolute;
		right: 0;
		top: 0;
		width: 0.7rem;
		height: 0.7rem;
		border-radius: 50%;
		background: #fff4e0;
		box-shadow:
			0 0 0 2px #ff8a3d,
			0 0 10px #ff9b3d;
	}
	.tracklist {
		display: flex;
		flex-wrap: wrap;
		gap: 0.3rem;
		margin: 0.2rem 0 0;
		padding: 0;
		list-style: none;
	}
	.tracklist button {
		min-height: 1.9rem;
		padding: 0 0.6rem;
		border: 1px solid rgba(255, 179, 71, 0.3);
		border-radius: 999px;
		background: rgba(255, 179, 71, 0.08);
		color: #ffd29a;
		font: inherit;
		font-size: 0.74rem;
		cursor: pointer;
	}
	.tracklist button:hover {
		background: rgba(255, 179, 71, 0.18);
	}
	.hint {
		margin: 0;
		font-size: 0.72rem;
		color: var(--text-2);
		border-top: 1px solid var(--panel-line);
		padding-top: 0.6rem;
	}
	@media (max-width: 1100px) {
		.legend {
			bottom: 8.4rem;
			left: 0.6rem;
		}
	}
</style>

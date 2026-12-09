<script lang="ts">
	import { onMount } from 'svelte';
	import { layerState } from '$lib/state/layers.svelte';
	import { manifestState } from '$lib/state/manifest.svelte';
	import { timeState } from '$lib/state/time.svelte';
	import { defaultHeading } from '$lib/wind/tailwind';
	import type { Layer } from '$lib/state/urlState';
	import { outlookWording } from '$lib/outlook/outlook';

	let { hasTracks = false }: { hasTracks?: boolean } = $props();

	let open = $state(true);

	const items: { id: Layer; label: string; sub: string }[] = [
		{ id: 'wind', label: 'Wind', sub: 'Live flow' },
		{ id: 'outlook', label: 'Outlook', sub: 'Migration forecast' },
		{ id: 'birds', label: 'Birds', sub: 'Recent sightings' },
		{ id: 'tracks', label: 'Tagged birds', sub: 'Satellite journeys' }
	];
	const heights = [
		{ id: 'sfc', label: 'Surface' },
		{ id: 'p850', label: '1.5 km' },
		{ id: 'p700', label: '3 km' }
	];
	const available = $derived(
		heights.filter(
			(h) => (manifestState.manifest?.wind.levels as string[] | undefined)?.includes(h.id) ?? true
		)
	);
	const hasOutlook = $derived(!!manifestState.manifest?.outlook);
	const wording = $derived(outlookWording(manifestState.manifest?.outlook?.modelVersion));
	/** A layer row shows only when there is data behind it. */
	function hasData(id: Layer): boolean {
		if (id === 'outlook') return hasOutlook;
		if (id === 'birds') return !!manifestState.manifest?.sightings;
		if (id === 'tracks') return hasTracks;
		return true;
	}
	const month = $derived(timeState.ms ? new Date(timeState.ms).getUTCMonth() + 1 : 0);
	const canTail = $derived(month > 0 && defaultHeading(month) !== null);

	// folded on phones, so the map gets the screen
	onMount(() => {
		if (matchMedia('(max-width: 640px)').matches) open = false;
	});
</script>

<section class="layers panel" class:open aria-label="Map layers">
	<button class="head" aria-expanded={open} onclick={() => (open = !open)}>
		<svg viewBox="0 0 24 24" aria-hidden="true">
			<path d="m12 3 9 5-9 5-9-5 9-5Z" />
			<path d="m3 13 9 5 9-5" />
		</svg>
		<span class="eyebrow">Layers</span>
		<span class="chev" aria-hidden="true">{open ? '–' : '+'}</span>
	</button>

	{#if open}
		<div class="body">
			<div class="rows" role="group" aria-label="Show on map">
				{#each items as it (it.id)}
					{#if hasData(it.id)}
						<button
							class="row {it.id}"
							class:on={layerState.has(it.id)}
							aria-pressed={layerState.has(it.id)}
							onclick={() => layerState.toggle(it.id)}
						>
							<span class="dot" aria-hidden="true"></span>
							<span class="txt">
								<span class="label">{it.id === 'outlook' ? wording.title : it.label}</span>
								<span class="sub">
									{it.id === 'tracks' && manifestState.isSample
										? 'Sample journeys (synthetic)'
										: it.id === 'outlook'
											? wording.sub
											: it.sub}
								</span>
							</span>
							<span class="switch" aria-hidden="true"><span></span></span>
						</button>
					{/if}
				{/each}
			</div>

			<div class="group">
				<span class="eyebrow">Wind height</span>
				<div class="seg" role="group" aria-label="Wind height">
					{#each available as l (l.id)}
						<button
							class:on={timeState.level === l.id}
							aria-pressed={timeState.level === l.id}
							onclick={() => (timeState.level = l.id)}
						>
							{l.label}
						</button>
					{/each}
				</div>
			</div>

			<label class="arrows">
				<input type="checkbox" bind:checked={layerState.arrows} />
				Direction arrows
			</label>

			<div class="group">
				<span class="eyebrow">Colour wind by</span>
				<div class="seg" role="group" aria-label="Colour wind by">
					<button
						class:on={!layerState.tailwind || !canTail}
						aria-pressed={!layerState.tailwind || !canTail}
						onclick={() => (layerState.tailwind = false)}
					>
						Speed
					</button>
					<button
						class="tail"
						class:on={layerState.tailwind && canTail}
						aria-pressed={layerState.tailwind && canTail}
						disabled={!canTail}
						title={canTail
							? 'Colour wind by help or hindrance for migrating birds'
							: 'Little migration this month'}
						onclick={() => (layerState.tailwind = true)}
					>
						Tailwind
					</button>
				</div>
				{#if !canTail}
					<p class="note">Tailwind colours return in spring and autumn migration.</p>
				{:else if layerState.tailwind}
					<label class="cb">
						<input type="checkbox" bind:checked={layerState.colorBlind} />
						Blue / orange colours
					</label>
				{/if}
			</div>
		</div>
	{/if}
</section>

<style>
	.layers {
		position: absolute;
		z-index: 10;
		right: 0.75rem;
		top: 4rem;
		width: 15.5rem;
		overflow: hidden;
		animation: rise 0.5s var(--ease) both;
		animation-delay: 0.3s;
	}
	.layers:not(.open) {
		width: auto;
	}
	.head {
		display: flex;
		align-items: center;
		gap: 0.55rem;
		width: 100%;
		min-height: 2.75rem;
		padding: 0 0.9rem;
		border: 0;
		background: transparent;
		color: var(--text);
		cursor: pointer;
	}
	.head svg {
		width: 1.05rem;
		height: 1.05rem;
		fill: none;
		stroke: var(--text);
		stroke-width: 1.8;
		stroke-linejoin: round;
	}
	.chev {
		margin-left: auto;
		color: var(--text-2);
	}
	.body {
		display: grid;
		gap: 0.9rem;
		padding: 0 0.6rem 0.8rem;
	}
	.rows {
		display: grid;
		gap: 0.2rem;
	}
	.row {
		--c: var(--wind-slow);
		display: flex;
		align-items: center;
		gap: 0.7rem;
		min-height: 3rem;
		padding: 0 0.5rem;
		border: 0;
		border-radius: 12px;
		background: transparent;
		color: var(--text);
		text-align: left;
		font: inherit;
		cursor: pointer;
		transition: background 0.2s;
	}
	.row:hover {
		background: rgba(255, 255, 255, 0.05);
	}
	.row.outlook {
		--c: #ff8a3d;
	}
	.row.birds {
		--c: var(--bird-light);
	}
	.row.tracks {
		--c: #ffd29a;
	}
	.row.tracks .dot {
		border-radius: 2px;
		height: 0.2rem;
		width: 1rem;
	}
	.arrows {
		display: flex;
		align-items: center;
		gap: 0.5rem;
		min-height: 2rem;
		padding: 0 0.4rem;
		font-size: 0.82rem;
		color: var(--text);
		cursor: pointer;
	}
	.arrows input {
		width: 1rem;
		height: 1rem;
		accent-color: var(--wind-slow);
	}
	.dot {
		width: 0.7rem;
		height: 0.7rem;
		border-radius: 50%;
		background: var(--c);
		box-shadow: 0 0 10px var(--c);
		opacity: 0.35;
		transition: opacity 0.25s;
	}
	.row.wind .dot {
		border-radius: 2px;
		height: 0.25rem;
		width: 1rem;
	}
	.row.on .dot {
		opacity: 1;
	}
	.txt {
		display: grid;
		flex: 1;
	}
	.label {
		font-weight: 600;
		font-size: 0.92rem;
	}
	.sub {
		font-size: 0.74rem;
		color: var(--text-2);
	}
	.switch {
		position: relative;
		width: 2.1rem;
		height: 1.2rem;
		border-radius: 999px;
		background: rgba(255, 255, 255, 0.12);
		transition: background 0.25s;
	}
	.switch span {
		position: absolute;
		top: 0.15rem;
		left: 0.15rem;
		width: 0.9rem;
		height: 0.9rem;
		border-radius: 50%;
		background: var(--text);
		transition: transform 0.25s var(--ease);
	}
	.row.on .switch {
		background: var(--c);
	}
	.row.on .switch span {
		transform: translateX(0.9rem);
		background: #0b1222;
	}
	.group {
		display: grid;
		gap: 0.4rem;
		padding: 0 0.4rem;
	}
	.seg {
		display: flex;
		padding: 0.2rem;
		border-radius: 12px;
		background: rgba(255, 255, 255, 0.06);
	}
	.seg button {
		flex: 1;
		min-height: 2.3rem;
		border: 0;
		border-radius: 9px;
		background: transparent;
		color: var(--text-2);
		font: inherit;
		font-size: 0.82rem;
		cursor: pointer;
		transition:
			background 0.2s,
			color 0.2s;
	}
	.seg button.on {
		background: rgba(92, 225, 230, 0.16);
		color: var(--wind-slow);
		box-shadow: 0 0 0 1px rgba(92, 225, 230, 0.35) inset;
	}
	.seg button.tail.on {
		background: rgba(74, 222, 128, 0.14);
		color: var(--tail);
		box-shadow: 0 0 0 1px rgba(74, 222, 128, 0.35) inset;
	}
	.seg button:disabled {
		opacity: 0.4;
		cursor: not-allowed;
	}
	.note {
		margin: 0;
		font-size: 0.74rem;
		color: var(--text-2);
	}
	.cb {
		display: flex;
		gap: 0.5rem;
		align-items: center;
		font-size: 0.8rem;
		color: var(--text-2);
	}
	@media (max-width: 860px) {
		.layers {
			top: 7.2rem;
			right: 0.6rem;
		}
		.layers.open {
			width: min(15.5rem, calc(100vw - 1.2rem));
		}
	}
</style>

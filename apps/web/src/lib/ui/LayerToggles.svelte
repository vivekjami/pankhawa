<script lang="ts">
	import { layerState } from '$lib/state/layers.svelte';
	import { timeState } from '$lib/state/time.svelte';
	import { defaultHeading } from '$lib/wind/tailwind';
	import type { Layer } from '$lib/state/urlState';

	const items: { id: Layer; label: string }[] = [
		{ id: 'wind', label: 'Wind' },
		{ id: 'birds', label: 'Birds' }
	];

	const month = $derived(timeState.ms ? new Date(timeState.ms).getUTCMonth() + 1 : 0);
	const canTail = $derived(month > 0 && defaultHeading(month) !== null);
</script>

<div class="toggles" role="group" aria-label="Map layers">
	{#each items as it (it.id)}
		<button
			class={it.id}
			class:on={layerState.has(it.id)}
			aria-pressed={layerState.has(it.id)}
			onclick={() => layerState.toggle(it.id)}
		>
			{it.label}
		</button>
	{/each}
	<button
		class="tail"
		class:on={layerState.tailwind && canTail}
		aria-pressed={layerState.tailwind && canTail}
		disabled={!canTail}
		title={canTail
			? 'Colour wind by help or hindrance for migrating birds'
			: 'Little migration this month'}
		onclick={() => (layerState.tailwind = !layerState.tailwind)}
	>
		Tailwind
	</button>
	{#if layerState.tailwind && canTail}
		<button
			class="cb"
			class:on={layerState.colorBlind}
			aria-pressed={layerState.colorBlind}
			onclick={() => (layerState.colorBlind = !layerState.colorBlind)}
		>
			Blue / orange
		</button>
	{/if}
</div>

<style>
	.toggles {
		position: absolute;
		z-index: 10;
		right: 0.75rem;
		top: 4rem;
		display: grid;
		gap: 0.35rem;
	}
	button {
		min-height: 2.75rem;
		min-width: 4.5rem;
		padding: 0 0.8rem;
		border-radius: var(--radius);
		border: 1px solid var(--terrain-line);
		background: var(--glass);
		backdrop-filter: blur(16px);
		color: var(--text-2);
		cursor: pointer;
	}
	button.on.wind {
		color: var(--wind-slow);
		border-color: var(--wind-slow);
	}
	button.on.tail,
	button.on.cb {
		color: var(--tail);
		border-color: var(--tail);
	}
	button:disabled {
		opacity: 0.45;
		cursor: not-allowed;
	}
	button.on.birds {
		color: var(--bird-light);
		border-color: var(--bird-light);
	}
</style>

<script lang="ts">
	import { manifestState } from '$lib/state/manifest.svelte';
	import { timeState } from '$lib/state/time.svelte';
	import { formatValid, parseValid } from '$lib/wind/time';

	const frames = $derived(manifestState.manifest?.wind.frames ?? []);
	const min = $derived(frames.length ? parseValid(frames[0].valid) : 0);
	const max = $derived(frames.length ? parseValid(frames[frames.length - 1].valid) : 0);

	const fmt = (tz: string) =>
		new Intl.DateTimeFormat('en-GB', {
			timeZone: tz,
			weekday: 'short',
			day: 'numeric',
			month: 'short',
			hour: '2-digit',
			minute: '2-digit',
			hour12: false
		});
	const utc = fmt('UTC');
	const ist = fmt('Asia/Kolkata');
	const label = $derived(
		timeState.ms ? `${utc.format(timeState.ms)} UTC · ${ist.format(timeState.ms)} IST` : ''
	);

	function onInput(e: Event) {
		timeState.pause();
		timeState.ms = Number((e.currentTarget as HTMLInputElement).value);
	}
	function toggle() {
		if (timeState.playing) timeState.pause();
		else timeState.play(min, max);
	}
	const levels = [
		{ id: 'sfc', label: 'Surface' },
		{ id: 'p850', label: '1.5 km' },
		{ id: 'p700', label: '3 km' }
	];
</script>

{#if frames.length}
	<section class="scrubber" aria-label="Time and height">
		<div class="top">
			<button class="play" onclick={toggle} aria-label={timeState.playing ? 'Pause' : 'Play'}>
				{timeState.playing ? '❚❚' : '▶'}
			</button>
			<output aria-live="off">{label}</output>
			<div class="levels" role="group" aria-label="Wind height">
				{#each levels as l (l.id)}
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
		<input
			type="range"
			{min}
			{max}
			step={3_600_000}
			value={timeState.ms}
			oninput={onInput}
			aria-label="Forecast time"
			aria-valuetext={formatValid(timeState.ms)}
		/>
	</section>
{/if}

<style>
	.scrubber {
		position: absolute;
		z-index: 10;
		left: 50%;
		bottom: 1.75rem;
		transform: translateX(-50%);
		width: min(34rem, calc(100% - 1.5rem));
		display: grid;
		gap: 0.4rem;
		padding: 0.6rem 0.8rem;
		border-radius: var(--radius);
		background: var(--glass);
		backdrop-filter: blur(16px);
		color: var(--text);
		font-size: 0.8rem;
	}
	.top {
		display: flex;
		align-items: center;
		gap: 0.6rem;
		flex-wrap: wrap;
	}
	output {
		flex: 1;
		font-variant-numeric: tabular-nums;
	}
	button {
		min-width: 2.75rem;
		min-height: 2.75rem;
		border: 1px solid var(--line, #ffffff30);
		border-radius: var(--radius);
		background: transparent;
		color: inherit;
		cursor: pointer;
	}
	.levels {
		display: flex;
		gap: 0.25rem;
	}
	.levels button {
		padding: 0 0.6rem;
	}
	.levels button.on {
		border-color: var(--air, #5ce1e6);
		color: var(--air, #5ce1e6);
	}
	input[type='range'] {
		width: 100%;
		accent-color: var(--air, #5ce1e6);
		min-height: 2rem;
	}
	@media (max-width: 640px) {
		.scrubber {
			left: 0.75rem;
			right: 0.75rem;
			width: auto;
			transform: none;
			bottom: 0.75rem;
		}
	}
</style>

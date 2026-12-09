<script lang="ts">
	import * as SunCalc from 'suncalc';
	import { manifestState } from '$lib/state/manifest.svelte';
	import { timeState } from '$lib/state/time.svelte';
	import { formatValid, parseValid } from '$lib/wind/time';

	const HOUR = 3_600_000;
	const frames = $derived(manifestState.manifest?.wind.frames ?? []);
	const min = $derived(frames.length ? parseValid(frames[0].valid) : 0);
	const max = $derived(frames.length ? parseValid(frames[frames.length - 1].valid) : 0);
	const span = $derived(Math.max(1, max - min));
	const frac = (ms: number) => Math.min(1, Math.max(0, (ms - min) / span));

	const fmt = (o: Intl.DateTimeFormatOptions) => new Intl.DateTimeFormat('en-GB', o);
	const istDay = fmt({
		timeZone: 'Asia/Kolkata',
		weekday: 'short',
		day: 'numeric',
		month: 'short'
	});
	const istTime = fmt({
		timeZone: 'Asia/Kolkata',
		hour: '2-digit',
		minute: '2-digit',
		hour12: false
	});
	const utcTime = fmt({ timeZone: 'UTC', hour: '2-digit', minute: '2-digit', hour12: false });
	const tickDay = fmt({ timeZone: 'Asia/Kolkata', weekday: 'short', day: 'numeric' });
	const tickDate = fmt({ timeZone: 'Asia/Kolkata', day: 'numeric', month: 'short' });
	const MAX_LABELS = 8;

	const nowMs = $derived(manifestState.isSample ? max : Date.now());
	const isForecast = $derived(timeState.ms > nowMs + HOUR);

	/** Night and day along the track: the sun's height over central India, every 2 hours. */
	const skyGradient = $derived.by(() => {
		if (!frames.length) return 'none';
		const stops: string[] = [];
		for (let t = min; t <= max + 1; t += 2 * HOUR) {
			const alt = SunCalc.getPosition(new Date(t), 22, 78).altitude; // radians
			const day = Math.min(1, Math.max(0, (alt + 0.1) / 0.5));
			const a = (0.05 + 0.2 * day).toFixed(2);
			stops.push(`rgba(140, 170, 220, ${a}) ${(frac(t) * 100).toFixed(1)}%`);
		}
		return `linear-gradient(90deg, ${stops.join(', ')})`;
	});

	/**
	 * A tick for each IST midnight. With weeks of history only every few days is labelled
	 * (counting back from the newest, so the days around now always have one).
	 */
	const days = $derived.by(() => {
		const ticks: number[] = [];
		if (!frames.length) return [];
		const off = 5.5 * HOUR;
		let t = Math.ceil((min + off) / (24 * HOUR)) * 24 * HOUR - off;
		for (; t <= max; t += 24 * HOUR) ticks.push(t);
		const stride = Math.ceil(ticks.length / MAX_LABELS);
		const f = stride > 1 ? tickDate : tickDay;
		return ticks.map((ms, i) => ({
			ms,
			label: (ticks.length - 1 - i) % stride === 0 ? f.format(ms) : ''
		}));
	});

	/** Outlook nights (18:00 to 06:00 IST), where they overlap the track. */
	const nights = $derived.by(() => {
		const list = manifestState.manifest?.outlook?.nights ?? [];
		return list
			.map((d) => {
				const start = Date.parse(`${d}T18:00:00+05:30`);
				return { d, a: frac(start), b: frac(start + 12 * HOUR) };
			})
			.filter((n) => n.b > n.a);
	});

	const updated = $derived.by(() => {
		const g = manifestState.manifest?.generatedAt;
		if (!g) return '';
		if (manifestState.isSample) return 'Sample data';
		const h = Math.round((nowMs - Date.parse(g)) / HOUR);
		return h <= 0 ? 'Updated just now' : `Updated ${h} h ago`;
	});

	function onInput(e: Event) {
		timeState.pause();
		timeState.ms = Number((e.currentTarget as HTMLInputElement).value);
	}
	function toggle() {
		if (timeState.playing) timeState.pause();
		else timeState.play(min, max);
	}
	function step(hours: number) {
		timeState.pause();
		const t = Math.round(timeState.ms / (3 * HOUR)) * 3 * HOUR + hours * HOUR;
		timeState.ms = Math.min(max, Math.max(min, t));
	}

	function onkey(e: KeyboardEvent) {
		const el = e.target as HTMLElement | null;
		if (el?.closest('input, textarea, select, [contenteditable]')) return;
		if (e.key === ' ') {
			e.preventDefault();
			toggle();
		} else if (e.key === 'ArrowRight') step(3);
		else if (e.key === 'ArrowLeft') step(-3);
	}
</script>

<svelte:window onkeydown={onkey} />

{#if frames.length}
	<section class="timebar panel" aria-label="Time">
		<div class="controls">
			<button class="step" onclick={() => step(-6)} aria-label="6 hours earlier">
				<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M11 6 5 12l6 6M19 6l-6 6 6 6" /></svg>
			</button>
			<button
				class="play"
				class:playing={timeState.playing}
				onclick={toggle}
				aria-label={timeState.playing ? 'Pause' : 'Play'}
			>
				{#if timeState.playing}
					<svg viewBox="0 0 24 24" aria-hidden="true">
						<path class="fill" d="M7 5h3.5v14H7zM13.5 5H17v14h-3.5z" />
					</svg>
				{:else}
					<svg viewBox="0 0 24 24" aria-hidden="true">
						<path class="fill" d="M8 5.5v13l11-6.5z" />
					</svg>
				{/if}
			</button>
			<button class="step" onclick={() => step(6)} aria-label="6 hours later">
				<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m13 6 6 6-6 6M5 6l6 6-6 6" /></svg>
			</button>
			<output class="when" aria-live="off">
				<span class="day">{timeState.ms ? istDay.format(timeState.ms) : ''}</span>
				<span class="time">
					{timeState.ms ? istTime.format(timeState.ms) : ''}<small> IST</small>
				</span>
				<span class="meta">
					{timeState.ms ? utcTime.format(timeState.ms) : ''} UTC
					<span class="badge" class:fc={isForecast}>{isForecast ? 'Forecast' : 'Analysis'}</span>
				</span>
			</output>
			<span class="updated">{updated}</span>
		</div>

		<div class="track">
			<div class="sky" style:background={skyGradient} aria-hidden="true"></div>
			{#each nights as n (n.d)}
				<span
					class="night"
					style:left="{n.a * 100}%"
					style:width="{(n.b - n.a) * 100}%"
					title="Migration outlook: night of {n.d}"
					aria-hidden="true"
				></span>
			{/each}
			<span class="fill-bar" style:width="{frac(timeState.ms) * 100}%" aria-hidden="true"></span>
			<span class="now" style:left="{frac(nowMs) * 100}%" aria-hidden="true"><i>Now</i></span>
			<input
				type="range"
				{min}
				{max}
				step={HOUR}
				value={timeState.ms}
				oninput={onInput}
				aria-label="Forecast time"
				aria-valuetext={formatValid(timeState.ms)}
			/>
			<div class="days" aria-hidden="true">
				{#each days as d (d.ms)}
					<span style:left="{frac(d.ms) * 100}%">{d.label}</span>
				{/each}
			</div>
		</div>
	</section>
{/if}

<style>
	.timebar {
		position: absolute;
		z-index: 10;
		left: 50%;
		bottom: 1.6rem;
		translate: -50% 0; /* not transform: the rise animation owns that */
		width: min(46rem, calc(100% - 26rem));
		min-width: 30rem;
		padding: 0.7rem 1rem 0.5rem;
		display: grid;
		gap: 0.55rem;
		animation: rise 0.6s var(--ease) both;
		animation-delay: 0.45s;
	}
	.controls {
		display: flex;
		align-items: center;
		gap: 0.35rem;
	}
	button {
		display: grid;
		place-items: center;
		border: 0;
		background: transparent;
		color: var(--text);
		cursor: pointer;
	}
	svg {
		width: 1.1rem;
		height: 1.1rem;
		fill: none;
		stroke: currentColor;
		stroke-width: 2;
		stroke-linecap: round;
		stroke-linejoin: round;
	}
	svg .fill {
		fill: currentColor;
		stroke: none;
	}
	.step {
		width: 2.4rem;
		height: 2.75rem;
		border-radius: 10px;
		color: var(--text-2);
	}
	.step:hover {
		color: var(--text);
		background: rgba(255, 255, 255, 0.06);
	}
	.play {
		width: 2.9rem;
		height: 2.9rem;
		border-radius: 50%;
		background: var(--wind-slow);
		color: #04121a;
		box-shadow: 0 0 22px rgba(92, 225, 230, 0.45);
		transition: transform 0.2s var(--ease);
	}
	.play svg {
		width: 1.25rem;
		height: 1.25rem;
	}
	.play:hover {
		transform: scale(1.06);
	}
	.play.playing {
		animation: glow 1.6s ease-in-out infinite;
	}
	@keyframes glow {
		50% {
			box-shadow: 0 0 34px rgba(92, 225, 230, 0.75);
		}
	}
	.when {
		display: grid;
		grid-template-columns: auto auto;
		column-gap: 0.6rem;
		align-items: baseline;
		margin-left: 0.6rem;
		font-variant-numeric: tabular-nums;
	}
	.day {
		color: var(--text-2);
		font-size: 0.8rem;
	}
	.time {
		grid-row: span 2;
		font-family: var(--font-display);
		font-size: 1.55rem;
		font-weight: 600;
		letter-spacing: -0.01em;
	}
	.time small {
		font-size: 0.7rem;
		color: var(--text-2);
		font-weight: 500;
	}
	.meta {
		font-size: 0.72rem;
		color: var(--text-2);
	}
	.badge {
		margin-left: 0.3rem;
		padding: 0.05rem 0.4rem;
		border-radius: 999px;
		background: rgba(255, 255, 255, 0.08);
	}
	.badge.fc {
		background: rgba(92, 225, 230, 0.15);
		color: var(--wind-slow);
	}
	.updated {
		margin-left: auto;
		font-size: 0.72rem;
		color: var(--text-2);
	}
	.track {
		position: relative;
		height: 2.6rem;
	}
	.sky,
	.fill-bar,
	.night {
		position: absolute;
		top: 0.55rem;
		height: 0.55rem;
		border-radius: 999px;
		pointer-events: none;
	}
	.sky {
		left: 0;
		right: 0;
	}
	.fill-bar {
		left: 0;
		background: linear-gradient(90deg, rgba(92, 225, 230, 0.15), rgba(92, 225, 230, 0.7));
	}
	.night {
		top: 1.25rem;
		height: 0.18rem;
		background: #ff8a3d;
		box-shadow: 0 0 8px rgba(255, 138, 61, 0.8);
	}
	.now {
		position: absolute;
		top: 0.3rem;
		width: 2px;
		height: 1.05rem;
		margin-left: -1px;
		background: var(--bird-light);
		pointer-events: none;
	}
	.now i {
		position: absolute;
		bottom: 100%;
		left: 50%;
		transform: translateX(-50%);
		font-style: normal;
		font-size: 0.62rem;
		color: var(--bird-light);
		line-height: 1;
		margin-bottom: 1px;
	}
	input[type='range'] {
		position: absolute;
		inset: 0 0 auto 0;
		width: 100%;
		height: 1.65rem;
		margin: 0;
		background: transparent;
		appearance: none;
		-webkit-appearance: none;
		cursor: pointer;
	}
	input[type='range']::-webkit-slider-runnable-track {
		height: 1.65rem;
		background: transparent;
	}
	input[type='range']::-moz-range-track {
		background: transparent;
	}
	input[type='range']::-webkit-slider-thumb {
		-webkit-appearance: none;
		width: 1.2rem;
		height: 1.2rem;
		margin-top: 0.22rem;
		border-radius: 50%;
		background: #fff;
		border: 3px solid var(--wind-slow);
		box-shadow: 0 0 14px rgba(92, 225, 230, 0.8);
	}
	input[type='range']::-moz-range-thumb {
		width: 0.9rem;
		height: 0.9rem;
		border-radius: 50%;
		background: #fff;
		border: 3px solid var(--wind-slow);
		box-shadow: 0 0 14px rgba(92, 225, 230, 0.8);
	}
	input[type='range']:focus-visible {
		outline: 2px solid var(--wind-slow);
		outline-offset: 4px;
		border-radius: 999px;
	}
	.days {
		position: absolute;
		left: 0;
		right: 0;
		top: 1.6rem;
		height: 1rem;
	}
	.days span {
		position: absolute;
		transform: translateX(-50%);
		font-size: 0.66rem;
		color: var(--text-2);
		white-space: nowrap;
	}
	.days span::before {
		content: '';
		position: absolute;
		left: 50%;
		top: -0.55rem;
		width: 1px;
		height: 0.35rem;
		background: rgba(255, 255, 255, 0.25);
	}
	@media (max-width: 1100px) {
		.timebar {
			width: auto;
			min-width: 0;
			left: 0.6rem;
			right: 0.6rem;
			translate: none;
			bottom: 0.6rem;
		}
	}
	@media (max-width: 520px) {
		.updated,
		.day {
			display: none;
		}
		.time {
			font-size: 1.3rem;
		}
	}
</style>

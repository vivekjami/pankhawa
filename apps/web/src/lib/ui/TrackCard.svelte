<script lang="ts">
	import { km, type Track } from '$lib/tracks/tracks';
	import { loadCities, nearestPlace } from '$lib/sky/places';
	import type { WindController } from '$lib/wind/controller';
	import { windSummary } from '$lib/sky/tonight';
	import { tail } from '$lib/wind/tailwind';

	let {
		track,
		controller,
		onclose
	}: { track: Track; controller: WindController | null; onclose: () => void } = $props();

	const DAY = 86_400_000;
	const date = new Intl.DateTimeFormat('en-GB', {
		day: 'numeric',
		month: 'short',
		timeZone: 'UTC'
	});

	const info = $derived(track.info);
	const synthetic = $derived(/synthetic/i.test(info.credit));
	const days = $derived(
		Math.max(1, Math.round((Date.parse(info.end) - Date.parse(info.start)) / DAY))
	);
	const last = $derived(track.coords[track.coords.length - 1]);

	/** Heading over the last day of the track, as a unit vector (east, north). */
	const heading = $derived.by(() => {
		const n = track.times.length;
		const cut = track.times[n - 1] - DAY;
		let i = n - 1;
		while (i > 0 && track.times[i] > cut) i--;
		const a = track.coords[i];
		const b = track.coords[n - 1];
		const moved = km(a, b);
		if (moved < 15) return null; // resting
		const x = (b[0] - a[0]) * Math.cos((b[1] * Math.PI) / 180);
		const y = b[1] - a[1];
		const d = Math.hypot(x, y);
		return {
			v: [x / d, y / d] as const,
			kmPerDay: Math.round((moved * DAY) / (track.times[n - 1] - track.times[i]))
		};
	});

	let near = $state('');
	let wind = $state<{ kmh: number; from: string; tailKmh: number | null } | null>(null);

	$effect(() => {
		const [lon, lat] = last;
		let live = true;
		near = '';
		wind = null;
		loadCities().then((all) => {
			const p = nearestPlace(all, lat, lon, 120);
			if (live) near = p ? `near ${p.name}` : `${lat.toFixed(1)}°, ${lon.toFixed(1)}°`;
		});
		const h = heading;
		controller?.windAt(lon, lat).then((rows) => {
			const r = rows.find((x) => x.level === 'p850') ?? rows[0];
			if (!live || !r) return;
			const s = windSummary(r.u, r.v);
			wind = {
				kmh: s.kmh,
				from: s.from,
				tailKmh: h ? Math.round(tail(r.u, r.v, h.v) * 3.6) : null
			};
		});
		return () => (live = false);
	});
</script>

<article class="card panel" aria-label="Journey of a tagged {track.name}">
	<header>
		<div>
			<span class="eyebrow">
				Tagged bird {#if synthetic}<span class="sample">sample</span>{/if}
			</span>
			<h2>{track.name}</h2>
			<span class="dim">{info.individual}</span>
		</div>
		<button class="close" onclick={onclose} aria-label="Close details">
			<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18" /></svg>
		</button>
	</header>

	<div class="stats">
		<div><b>{info.distanceKm.toLocaleString('en-IN')}</b><span>km flown</span></div>
		<div><b>{days}</b><span>days</span></div>
		<div><b>{Math.round(info.distanceKm / days)}</b><span>km / day</span></div>
	</div>

	<p class="span">{date.format(Date.parse(info.start))} → {date.format(Date.parse(info.end))}</p>

	<section>
		<h3>Latest position</h3>
		<p>{near || '…'}</p>
		<p class="dim">
			{heading
				? `Moving about ${heading.kmPerDay} km a day`
				: 'Resting: barely moved in the last day'}
		</p>
	</section>

	{#if wind}
		<section>
			<h3>Wind there now <span class="dim">1.5 km up</span></h3>
			<p><b class="big">{wind.kmh}</b> km/h from the {wind.from}</p>
			{#if wind.tailKmh !== null}
				<p class="tag" class:good={wind.tailKmh > 10} class:bad={wind.tailKmh < -10}>
					{wind.tailKmh > 10
						? `Tailwind: +${wind.tailKmh} km/h along its heading`
						: wind.tailKmh < -10
							? `Headwind: ${wind.tailKmh} km/h against its heading`
							: 'Mostly crosswind for its heading'}
				</p>
			{/if}
		</section>
	{/if}

	<p class="credit">{info.credit}</p>
</article>

<style>
	.card {
		position: absolute;
		z-index: 12;
		left: 0.75rem;
		top: 4rem;
		width: 20rem;
		max-height: calc(100% - 15rem);
		overflow: auto;
		padding: 1rem 1.1rem;
		font-size: 0.86rem;
		background: var(--panel-solid);
		animation: rise 0.35s var(--ease);
	}
	header {
		display: flex;
		justify-content: space-between;
		align-items: flex-start;
	}
	h2 {
		margin: 0.15rem 0 0;
		font-family: var(--font-display);
		font-size: 1.35rem;
		color: #ffd29a;
	}
	.sample {
		margin-left: 0.3rem;
		padding: 0 0.4rem;
		border-radius: 999px;
		background: rgba(255, 255, 255, 0.1);
		color: var(--text);
		letter-spacing: 0.04em;
	}
	.close {
		display: grid;
		place-items: center;
		width: 2.4rem;
		height: 2.4rem;
		border: 0;
		border-radius: 50%;
		background: rgba(255, 255, 255, 0.06);
		color: var(--text-2);
		cursor: pointer;
	}
	svg {
		width: 1.05rem;
		height: 1.05rem;
		fill: none;
		stroke: currentColor;
		stroke-width: 2;
		stroke-linecap: round;
	}
	.stats {
		display: grid;
		grid-template-columns: repeat(3, 1fr);
		gap: 0.4rem;
		margin-top: 0.9rem;
	}
	.stats div {
		display: grid;
		padding: 0.55rem;
		border-radius: 12px;
		background: rgba(255, 179, 71, 0.08);
	}
	.stats b {
		font-family: var(--font-display);
		font-size: 1.15rem;
		color: var(--bird-light);
	}
	.stats span {
		font-size: 0.7rem;
		color: var(--text-2);
	}
	.span {
		margin: 0.6rem 0 0;
		color: var(--text-2);
		font-size: 0.78rem;
	}
	section {
		margin-top: 0.9rem;
		padding-top: 0.8rem;
		border-top: 1px solid var(--panel-line);
	}
	h3 {
		margin: 0 0 0.4rem;
		font-size: 0.8rem;
		font-weight: 600;
	}
	p {
		margin: 0;
	}
	.dim {
		color: var(--text-2);
		font-weight: 400;
	}
	.big {
		font-family: var(--font-display);
		font-size: 1.1rem;
	}
	.tag {
		display: inline-block;
		margin-top: 0.4rem;
		padding: 0.15rem 0.55rem;
		border-radius: 999px;
		font-size: 0.76rem;
		background: rgba(200, 211, 230, 0.12);
		color: #c8d3e6;
	}
	.tag.good {
		background: rgba(74, 222, 128, 0.14);
		color: var(--tail);
	}
	.tag.bad {
		background: rgba(248, 113, 113, 0.14);
		color: var(--head);
	}
	.credit {
		margin-top: 0.9rem;
		font-size: 0.72rem;
		color: var(--text-2);
	}
	@media (max-width: 860px) {
		.card {
			top: 7.2rem;
		}
	}
	@media (max-width: 640px) {
		.card {
			left: 0;
			right: 0;
			top: auto;
			bottom: 0;
			width: auto;
			max-height: 62%;
			border-radius: var(--radius-lg) var(--radius-lg) 0 0;
			z-index: 30;
		}
	}
</style>

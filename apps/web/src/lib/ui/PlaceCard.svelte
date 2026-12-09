<script lang="ts">
	import type { Sightings } from '$lib/data/types';
	import { speciesName } from '$lib/data/species';
	import { outlookWording, reasonText, type OutlookLayer, RATINGS } from '$lib/outlook/outlook';
	import { nearbyMigrants, tonight, windSummary } from '$lib/sky/tonight';
	import { timeState } from '$lib/state/time.svelte';
	import { manifestState } from '$lib/state/manifest.svelte';
	import type { WindController } from '$lib/wind/controller';
	import { defaultHeading, tail } from '$lib/wind/tailwind';

	type Place = { name: string; sub?: string; lat: number; lon: number };
	let {
		place,
		controller,
		outlook,
		sightings,
		onclose
	}: {
		place: Place;
		controller: WindController | null;
		outlook: OutlookLayer | null;
		sightings: Sightings | null;
		onclose: () => void;
	} = $props();

	const HEIGHT: Record<string, string> = {
		sfc: 'Surface',
		p925: '750 m',
		p850: '1.5 km',
		p700: '3 km'
	};
	const ist = new Intl.DateTimeFormat('en-GB', {
		timeZone: 'Asia/Kolkata',
		hour: '2-digit',
		minute: '2-digit',
		hour12: false
	});
	const istWhen = new Intl.DateTimeFormat('en-GB', {
		timeZone: 'Asia/Kolkata',
		weekday: 'short',
		day: 'numeric',
		month: 'short',
		hour: '2-digit',
		minute: '2-digit',
		hour12: false
	});
	const dayFmt = new Intl.DateTimeFormat('en-GB', {
		weekday: 'short',
		day: 'numeric',
		timeZone: 'UTC'
	});

	type WindRow = { level: string; kmh: number; from: string; to: number; tail: number | null };
	let wind = $state<WindRow[] | null>(null);
	const SHOW_BIRDS = 8;
	let allBirds = $state(false);
	// a new place starts with the short list again
	$effect(() => {
		void place.lat;
		void place.lon;
		allBirds = false;
	});
	const wording = $derived(outlookWording(manifestState.manifest?.outlook?.modelVersion));
	let nights = $state<{ night: string; rating: string | null; intensity: number }[]>([]);
	let reasons = $state<{ text: string; up: boolean }[]>([]);

	// hourly is enough: during playback the time changes every frame
	const hourMs = $derived(Math.round(timeState.ms / 3_600_000) * 3_600_000);
	const heading = $derived(hourMs ? defaultHeading(new Date(hourMs).getUTCMonth() + 1) : null);

	$effect(() => {
		const { lat, lon } = place;
		const c = controller;
		void hourMs;
		const h = heading;
		if (!c) return;
		let live = true;
		c.windAt(lon, lat).then((rows) => {
			if (!live) return;
			wind = rows.map((r) => {
				const s = windSummary(r.u, r.v);
				return {
					level: r.level,
					kmh: s.kmh,
					from: s.from,
					to: (s.fromDeg + 180) % 360,
					tail: h ? tail(r.u, r.v, h) : null
				};
			});
		});
		return () => (live = false);
	});

	$effect(() => {
		const { lat, lon } = place;
		const o = outlook;
		nights = [];
		reasons = [];
		if (!o) return;
		let live = true;
		o.allAt(lon, lat)
			.then((all) => {
				if (live)
					nights = all.map((x) => ({
						night: x.night,
						rating: x.value?.rating ?? null,
						intensity: x.value?.intensity ?? 0
					}));
			})
			.catch(() => {});
		o.reasonsAt(lon, lat).then((r) => {
			const n1 = r?.n1;
			if (live && n1)
				reasons = n1.r.map((k, i) => ({ text: reasonText(k), up: (n1.s[i] ?? 0) >= 0 }));
		});
		return () => (live = false);
	});

	const sky = $derived(tonight(place.lat, place.lon, new Date()));
	const birds = $derived(sightings ? nearbyMigrants(sightings, place.lat, place.lon) : null);
	const ratingClass = (r: string | null) =>
		r ? `r${RATINGS.indexOf(r as (typeof RATINGS)[number])}` : 'none';
	const coord = (v: number, p: string, n: string) => `${Math.abs(v).toFixed(2)}°${v >= 0 ? p : n}`;
</script>

<article class="card panel" aria-label="Details for {place.name}">
	<header>
		<div>
			<span class="eyebrow">{place.sub ?? 'Selected point'}</span>
			<h2>{place.name}</h2>
			<span class="coords">{coord(place.lat, 'N', 'S')} · {coord(place.lon, 'E', 'W')}</span>
		</div>
		<button class="close" onclick={onclose} aria-label="Close details">
			<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18" /></svg>
		</button>
	</header>

	<section>
		<h3>Wind <span class="dim">{hourMs ? istWhen.format(hourMs) : ''} IST</span></h3>
		{#if wind === null}
			<p class="dim">Reading the wind…</p>
		{:else if !wind.length}
			<p class="dim">Not covered by the forecast area.</p>
		{:else}
			<ul class="winds">
				{#each wind as w (w.level)}
					<li class:current={w.level === timeState.level}>
						<span class="arrow" style:rotate="{w.to}deg" aria-hidden="true">
							<svg viewBox="0 0 24 24"><path d="M12 3 18 19l-6-4-6 4z" /></svg>
						</span>
						<span class="lvl">{HEIGHT[w.level] ?? w.level}</span>
						<span class="val"><b>{w.kmh}</b> km/h from the {w.from}</span>
						{#if w.tail !== null}
							<span class="tag" class:good={w.tail > 3} class:bad={w.tail < -3}>
								{w.tail > 3 ? 'Tailwind' : w.tail < -3 ? 'Headwind' : 'Crosswind'}
							</span>
						{/if}
					</li>
				{/each}
			</ul>
		{/if}
	</section>

	{#if manifestState.manifest?.outlook}
		<section>
			<h3>{wording.title} <span class="beta">beta</span></h3>
			{#if nights.length}
				<div class="nights">
					{#each nights as n (n.night)}
						<div class="night {ratingClass(n.rating)}">
							<span class="d">{dayFmt.format(Date.parse(`${n.night}T00:00:00Z`))}</span>
							<span class="r">{n.rating ?? '—'}</span>
							<span class="meter" aria-hidden="true">
								<i style:width="{Math.max(0, (n.intensity + 2) / 4) * 100}%"></i>
							</span>
						</div>
					{/each}
				</div>
				{#if reasons.length}
					<ul class="reasons">
						{#each reasons as r (r.text)}
							<li class:down={!r.up}>
								<span aria-hidden="true">{r.up ? '↑' : '↓'}</span>
								{r.text}
							</li>
						{/each}
					</ul>
				{/if}
			{:else}
				<p class="dim">No outlook for this spot.</p>
			{/if}
			{#if nights.length}
				<p class="dim note">{wording.note}</p>
			{/if}
		</section>
	{/if}

	<section>
		<h3>Birds nearby</h3>
		{#if birds}
			<p><b class="amber">{birds.species}</b> migrant species seen in the last week.</p>
			{#if birds.top.length}
				<ul class="chips">
					{#each allBirds ? birds.top : birds.top.slice(0, SHOW_BIRDS) as code (code)}
						<li>{birds.names[code] ?? speciesName(code)}</li>
					{/each}
				</ul>
				{#if birds.top.length > SHOW_BIRDS}
					<button class="more" onclick={() => (allBirds = !allBirds)}>
						{allBirds ? 'Show fewer' : `Show all ${birds.top.length}`}
					</button>
				{/if}
			{/if}
			{#if birds.species > birds.top.length}
				<p class="dim note">
					{birds.species - birds.top.length} sensitive or threatened
					{birds.species - birds.top.length === 1 ? 'species is' : 'species are'} counted but not named,
					to protect them.
				</p>
			{/if}
		{:else}
			<p class="dim">No recent sightings near here.</p>
		{/if}
	</section>

	<section class="sky">
		<div>
			<span class="eyebrow">Sunset</span>
			<b>{sky.sunset ? `${ist.format(sky.sunset)} IST` : 'No sunset today'}</b>
		</div>
		<div>
			<span class="eyebrow">Moon</span>
			<b>{sky.moon}</b>
			<span class="dim">{sky.moonPct}% lit</span>
		</div>
	</section>
</article>

<style>
	.card {
		position: absolute;
		z-index: 12;
		left: 0.75rem;
		top: 4rem;
		width: 21rem;
		max-height: calc(100% - 15rem);
		overflow: auto;
		padding: 1rem 1.1rem;
		font-size: 0.86rem;
		background: var(--panel-solid);
		animation: rise 0.35s var(--ease);
		scrollbar-width: thin;
	}
	header {
		display: flex;
		justify-content: space-between;
		align-items: flex-start;
		gap: 0.5rem;
	}
	h2 {
		margin: 0.15rem 0 0;
		font-family: var(--font-display);
		font-size: 1.35rem;
		line-height: 1.2;
	}
	.coords {
		font-size: 0.72rem;
		color: var(--text-2);
		font-variant-numeric: tabular-nums;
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
	.close:hover {
		color: var(--text);
	}
	svg {
		width: 1.05rem;
		height: 1.05rem;
		fill: none;
		stroke: currentColor;
		stroke-width: 2;
		stroke-linecap: round;
	}
	section {
		margin-top: 1rem;
		padding-top: 0.85rem;
		border-top: 1px solid var(--panel-line);
	}
	h3 {
		margin: 0 0 0.55rem;
		font-size: 0.8rem;
		font-weight: 600;
		letter-spacing: 0.04em;
	}
	p {
		margin: 0;
	}
	.dim {
		color: var(--text-2);
		font-weight: 400;
	}
	ul {
		list-style: none;
		margin: 0;
		padding: 0;
	}
	.winds {
		display: grid;
		gap: 0.3rem;
	}
	.winds li {
		display: grid;
		grid-template-columns: 1.6rem 4.2rem 1fr auto;
		align-items: center;
		gap: 0.4rem;
		padding: 0.35rem 0.4rem;
		border-radius: 10px;
	}
	.winds li.current {
		background: rgba(92, 225, 230, 0.08);
		box-shadow: 0 0 0 1px rgba(92, 225, 230, 0.2) inset;
	}
	.arrow {
		display: grid;
		place-items: center;
		width: 1.6rem;
		height: 1.6rem;
		border-radius: 50%;
		background: rgba(92, 225, 230, 0.12);
		transition: rotate 0.6s var(--ease);
	}
	.arrow svg {
		width: 0.95rem;
		height: 0.95rem;
		fill: var(--wind-slow);
		stroke: none;
	}
	.lvl {
		color: var(--text-2);
		font-size: 0.78rem;
	}
	.val b {
		font-family: var(--font-display);
		font-size: 1.05rem;
	}
	.tag {
		font-size: 0.68rem;
		padding: 0.1rem 0.45rem;
		border-radius: 999px;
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
	.note {
		margin-top: 8px;
		font-size: 12px;
	}
	.beta {
		margin-left: 0.25rem;
		padding: 0 0.35rem;
		border-radius: 999px;
		font-size: 0.62rem;
		background: rgba(255, 138, 61, 0.18);
		color: #ffb27a;
	}
	.nights {
		display: grid;
		grid-template-columns: repeat(3, 1fr);
		gap: 0.4rem;
	}
	.night {
		--c: #8a96ad;
		display: grid;
		gap: 0.2rem;
		padding: 0.5rem;
		border-radius: 12px;
		background: rgba(255, 255, 255, 0.04);
		border: 1px solid rgba(255, 255, 255, 0.06);
	}
	.night.r1 {
		--c: #ffcf8a;
	}
	.night.r2 {
		--c: #ff9b3d;
		background: rgba(255, 155, 61, 0.08);
	}
	.night.r3 {
		--c: #ff6b4a;
		background: rgba(255, 107, 74, 0.12);
		border-color: rgba(255, 107, 74, 0.35);
	}
	.night .d {
		font-size: 0.7rem;
		color: var(--text-2);
	}
	.night .r {
		font-weight: 700;
		color: var(--c);
	}
	.meter {
		height: 0.2rem;
		border-radius: 999px;
		background: rgba(255, 255, 255, 0.08);
		overflow: hidden;
	}
	.meter i {
		display: block;
		height: 100%;
		background: var(--c);
	}
	.reasons {
		margin-top: 0.55rem;
		display: grid;
		gap: 0.2rem;
		font-size: 0.8rem;
	}
	.reasons span {
		color: var(--tail);
	}
	.reasons li.down span {
		color: var(--head);
	}
	.amber {
		color: var(--bird-light);
		font-family: var(--font-display);
		font-size: 1.1rem;
	}
	.chips {
		display: flex;
		flex-wrap: wrap;
		gap: 0.3rem;
		margin-top: 0.5rem;
	}
	.more {
		margin-top: 0.45rem;
		padding: 0.2rem 0;
		background: none;
		border: 0;
		color: #ffd29a;
		font: inherit;
		font-size: 0.76rem;
		text-decoration: underline;
		cursor: pointer;
	}
	.chips li {
		padding: 0.2rem 0.55rem;
		border-radius: 999px;
		background: rgba(255, 179, 71, 0.12);
		color: #ffd29a;
		font-size: 0.76rem;
	}
	.sky {
		display: grid;
		grid-template-columns: 1fr 1fr;
		gap: 0.5rem;
	}
	.sky div {
		display: grid;
		gap: 0.1rem;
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

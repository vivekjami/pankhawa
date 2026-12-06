<script lang="ts">
	import { DATA_BASE } from '$lib/config';
	import { manifestState } from '$lib/state/manifest.svelte';
	import { loadSightings } from '$lib/sightings/sightings';
	import { nearbyMigrants, tonight, windSummary } from '$lib/sky/tonight';
	import { loadFrame, loadMeta } from '$lib/wind/frames';
	import { formatValid, nearest } from '$lib/wind/time';

	type Place = { id: number; name: string; hi?: string; lat: number; lon: number; kind: string };
	let { onpick }: { onpick?: (lat: number, lon: number) => void } = $props();

	let open = $state(false);
	let query = $state('');
	let cities = $state<Place[]>([]);
	let place = $state<{ name: string; lat: number; lon: number } | null>(null);
	let result = $state<{
		wind: string | null;
		sunset: string;
		moon: string;
		migrants: string;
	} | null>(null);
	let error = $state('');

	async function ensureCities() {
		if (cities.length) return;
		cities = (await import('../../../../../data/reference/cities.json')).default as Place[];
	}

	const matches = $derived(
		query.trim().length < 2
			? []
			: cities
					.filter(
						(c) =>
							c.name.toLowerCase().includes(query.trim().toLowerCase()) ||
							(c.hi ?? '').includes(query.trim())
					)
					.slice(0, 6)
	);

	const ist = new Intl.DateTimeFormat('en-GB', {
		timeZone: 'Asia/Kolkata',
		hour: '2-digit',
		minute: '2-digit',
		hour12: false
	});

	async function pick(p: { name: string; lat: number; lon: number }) {
		place = p;
		query = '';
		error = '';
		result = null;
		onpick?.(p.lat, p.lon);
		const t = tonight(p.lat, p.lon, new Date());
		const m = manifestState.manifest;
		let wind: string | null = null;
		let migrants = 'No recent sightings near here.';
		try {
			if (m) {
				const valid = nearest(
					m.wind.frames.map((f) => f.valid),
					t.at.getTime()
				);
				const f = m.wind.frames.find((x) => x.valid === valid);
				if (f && valid) {
					const meta = await loadMeta(DATA_BASE, f.run);
					const level = m.wind.levels.includes('p850') ? 'p850' : 'sfc';
					const field = await loadFrame(DATA_BASE, f.run, meta, 'r25', level, valid);
					const uv = [0, 0];
					if (field.sample(p.lon, p.lat, uv)) {
						const w = windSummary(uv[0], uv[1]);
						wind = `${w.kmh} km/h from the ${w.from} at ${level === 'p850' ? '1.5 km' : 'the surface'} (${formatValid(parseUtc(valid))})`;
					}
				}
				if (m.sightings?.latest) {
					const n = nearbyMigrants(
						await loadSightings(DATA_BASE, m.sightings.latest),
						p.lat,
						p.lon
					);
					if (n) migrants = `${n.species} migrant species seen nearby in the last week.`;
				}
			}
		} catch (e) {
			error = 'Some data could not be loaded.';
			console.warn(e);
		}
		result = {
			wind,
			sunset: t.sunset ? `${ist.format(t.sunset)} IST` : 'no sunset today',
			moon: `${t.moon}, ${t.moonPct}% lit`,
			migrants
		};
	}
	const parseUtc = (v: string) =>
		Date.UTC(+v.slice(0, 4), +v.slice(4, 6) - 1, +v.slice(6, 8), +v.slice(9, 11));

	function locate() {
		if (!navigator.geolocation) {
			error = 'Location is not available in this browser.';
			return;
		}
		// the position stays in this tab; it is never sent anywhere
		navigator.geolocation.getCurrentPosition(
			(pos) =>
				void pick({ name: 'Your location', lat: pos.coords.latitude, lon: pos.coords.longitude }),
			() => (error = 'Could not get your location. Search for a place instead.')
		);
	}
</script>

<button
	class="open"
	aria-expanded={open}
	onclick={async () => {
		open = !open;
		if (open) await ensureCities();
	}}
>
	My sky tonight
</button>

{#if open}
	<section class="panel" aria-label="My sky tonight">
		<label>
			<span>Search a place</span>
			<input type="search" bind:value={query} placeholder="Pune, Bharatpur, Chilika…" />
		</label>
		{#if matches.length}
			<ul class="matches">
				{#each matches as c (c.id)}
					<li><button onclick={() => pick(c)}>{c.name}{c.hi ? ` · ${c.hi}` : ''}</button></li>
				{/each}
			</ul>
		{/if}
		<button class="locate" onclick={locate}>Use my location</button>
		{#if error}<p class="err" role="status">{error}</p>{/if}
		{#if place && result}
			<h2>{place.name}</h2>
			<dl>
				<dt>Wind tonight</dt>
				<dd>{result.wind ?? 'Not covered by the forecast area'}</dd>
				<dt>Sunset</dt>
				<dd>{result.sunset}</dd>
				<dt>Moon</dt>
				<dd>{result.moon}</dd>
				<dt>Birds</dt>
				<dd>{result.migrants}</dd>
			</dl>
		{/if}
	</section>
{/if}

<style>
	.open {
		position: absolute;
		z-index: 11;
		right: 0.75rem;
		top: 11rem;
		min-height: 2.75rem;
		padding: 0 0.8rem;
		border-radius: var(--radius);
		border: 1px solid var(--bird-light);
		background: var(--glass);
		backdrop-filter: blur(16px);
		color: var(--bird-light);
		cursor: pointer;
	}
	.panel {
		position: absolute;
		z-index: 12;
		right: 0.75rem;
		top: 14.5rem;
		width: min(20rem, calc(100% - 1.5rem));
		max-height: calc(100% - 16rem);
		overflow: auto;
		padding: 0.9rem;
		border-radius: var(--radius);
		background: rgba(7, 11, 20, 0.92);
		backdrop-filter: blur(16px);
		color: var(--text);
		font-size: 0.9rem;
	}
	label {
		display: grid;
		gap: 0.25rem;
	}
	input {
		min-height: 2.75rem;
		padding: 0 0.6rem;
		border-radius: var(--radius);
		border: 1px solid var(--terrain-line);
		background: var(--land);
		color: var(--text);
	}
	.matches {
		list-style: none;
		margin: 0.4rem 0;
		padding: 0;
	}
	.matches button,
	.locate {
		width: 100%;
		min-height: 2.75rem;
		text-align: left;
		background: transparent;
		color: var(--text);
		border: 0;
		border-bottom: 1px solid var(--terrain-line);
		cursor: pointer;
	}
	.locate {
		color: var(--wind-slow);
	}
	h2 {
		font-family: var(--font-display);
		font-size: 1.1rem;
		margin: 0.8rem 0 0.3rem;
	}
	dt {
		color: var(--text-2);
		margin-top: 0.5rem;
	}
	dd {
		margin: 0;
	}
	.err {
		color: var(--head);
	}
	@media (max-width: 640px) {
		.panel {
			right: 0;
			left: 0;
			width: auto;
			top: auto;
			bottom: 0;
			max-height: 55%;
			border-radius: var(--radius) var(--radius) 0 0;
		}
	}
</style>

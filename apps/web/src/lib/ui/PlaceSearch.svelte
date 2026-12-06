<script lang="ts">
	import { loadCities, searchPlaces, type Place } from '$lib/sky/places';

	let { onpick }: { onpick: (p: { name: string; lat: number; lon: number }) => void } = $props();

	let query = $state('');
	let cities = $state<Place[]>([]);
	let active = $state(0);
	let error = $state('');
	let focused = $state(false);

	const matches = $derived(searchPlaces(cities, query));

	async function warm() {
		focused = true;
		if (!cities.length) cities = await loadCities();
	}

	function choose(p: { name: string; lat: number; lon: number }) {
		query = '';
		active = 0;
		error = '';
		onpick(p);
	}

	function onkey(e: KeyboardEvent) {
		if (!matches.length) return;
		if (e.key === 'ArrowDown') {
			active = (active + 1) % matches.length;
			e.preventDefault();
		} else if (e.key === 'ArrowUp') {
			active = (active - 1 + matches.length) % matches.length;
			e.preventDefault();
		} else if (e.key === 'Enter') {
			choose(matches[active]);
		} else if (e.key === 'Escape') {
			query = '';
		}
	}

	function locate() {
		if (!navigator.geolocation) {
			error = 'Location is not available in this browser.';
			return;
		}
		// the position stays in this tab; it is never sent anywhere
		navigator.geolocation.getCurrentPosition(
			(pos) =>
				choose({ name: 'Your location', lat: pos.coords.latitude, lon: pos.coords.longitude }),
			() => (error = 'Could not get your location. Search for a place instead.')
		);
	}
</script>

<div class="search" class:focused>
	<svg class="icon" viewBox="0 0 24 24" aria-hidden="true">
		<circle cx="11" cy="11" r="6.5" />
		<path d="m16 16 4.5 4.5" />
	</svg>
	<input
		type="search"
		bind:value={query}
		onfocus={warm}
		onblur={() => setTimeout(() => (focused = false), 150)}
		onkeydown={onkey}
		placeholder="Search a place: Pune, Chilika…"
		aria-label="Search a place"
		autocomplete="off"
	/>
	<button class="locate" onclick={locate} aria-label="Use my location" title="Use my location">
		<svg viewBox="0 0 24 24" aria-hidden="true">
			<circle cx="12" cy="12" r="3.5" />
			<path d="M12 2v3M12 19v3M2 12h3M19 12h3" />
			<circle cx="12" cy="12" r="7.5" />
		</svg>
	</button>
	{#if matches.length}
		<ul class="matches panel" role="listbox" aria-label="Places">
			{#each matches as c, i (c.id)}
				<li role="option" aria-selected={i === active}>
					<button
						class:active={i === active}
						onmousedown={(e) => e.preventDefault()}
						onclick={() => choose(c)}
					>
						<span>{c.name}</span>
						{#if c.hi}<span class="hi" lang="hi">{c.hi}</span>{/if}
					</button>
				</li>
			{/each}
		</ul>
	{/if}
	{#if error}<p class="err" role="status">{error}</p>{/if}
</div>

<style>
	.search {
		position: relative;
		display: flex;
		align-items: center;
		width: 100%;
		height: 2.75rem;
		border-radius: 999px;
		background: var(--panel);
		border: 1px solid var(--panel-line);
		backdrop-filter: blur(18px);
		box-shadow: var(--shadow);
		transition:
			border-color 0.2s,
			box-shadow 0.2s;
	}
	.search.focused {
		border-color: rgba(92, 225, 230, 0.5);
		box-shadow:
			var(--shadow),
			0 0 0 4px rgba(92, 225, 230, 0.12);
	}
	.icon {
		width: 1.1rem;
		height: 1.1rem;
		margin-left: 0.9rem;
		flex: none;
	}
	svg {
		fill: none;
		stroke: var(--text-2);
		stroke-width: 2;
		stroke-linecap: round;
	}
	input {
		flex: 1;
		min-width: 0;
		height: 100%;
		padding: 0 0.6rem;
		border: 0;
		background: transparent;
		color: var(--text);
		font: inherit;
		font-size: 0.92rem;
		outline: none;
	}
	input::placeholder {
		color: var(--text-2);
	}
	input::-webkit-search-cancel-button {
		display: none;
	}
	.locate {
		display: grid;
		place-items: center;
		width: 2.75rem;
		height: 2.75rem;
		border: 0;
		border-radius: 999px;
		background: transparent;
		cursor: pointer;
	}
	.locate svg {
		width: 1.2rem;
		height: 1.2rem;
		stroke: var(--wind-slow);
	}
	.locate:hover {
		background: rgba(92, 225, 230, 0.1);
	}
	.matches {
		position: absolute;
		top: calc(100% + 0.4rem);
		left: 0;
		right: 0;
		margin: 0;
		padding: 0.35rem;
		list-style: none;
		background: var(--panel-solid);
		animation: rise 0.25s var(--ease);
	}
	.matches button {
		display: flex;
		justify-content: space-between;
		width: 100%;
		min-height: 2.6rem;
		padding: 0 0.8rem;
		border: 0;
		border-radius: 10px;
		background: transparent;
		color: var(--text);
		font: inherit;
		text-align: left;
		cursor: pointer;
	}
	.matches button.active,
	.matches button:hover {
		background: rgba(92, 225, 230, 0.1);
	}
	.hi {
		color: var(--bird-light);
	}
	.err {
		position: absolute;
		top: calc(100% + 0.4rem);
		margin: 0;
		padding: 0.4rem 0.8rem;
		border-radius: var(--radius);
		background: var(--panel-solid);
		color: var(--head);
		font-size: 0.82rem;
	}
</style>

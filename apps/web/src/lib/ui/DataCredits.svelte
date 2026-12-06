<script lang="ts">
	import { manifestState } from '$lib/state/manifest.svelte';

	/** Every source and its credit line (README "Data sources and credits"). */
	const sources = [
		{ name: 'ECMWF Open Data (IFS)', used: 'Wind and weather forecasts', terms: 'CC BY 4.0' },
		{ name: 'NOAA GFS', used: 'Backup forecast', terms: 'NOAA open data' },
		{
			name: 'eBird (Cornell Lab of Ornithology)',
			used: 'Recent sightings',
			terms: 'eBird API Terms; non-commercial'
		},
		{
			name: 'Protomaps basemap (OpenStreetMap)',
			used: 'Base map',
			terms: '© OpenStreetMap contributors, ODbL'
		},
		{ name: 'GeoNames', used: 'Place names for search', terms: 'CC BY 4.0' },
		{ name: 'Noto Sans, Inter, Space Grotesk', used: 'Fonts', terms: 'SIL Open Font Licence' }
	];
</script>

<table>
	<caption class="sr">Data sources</caption>
	<thead>
		<tr>
			<th scope="col">Source</th><th scope="col">Used for</th><th scope="col">Licence or terms</th>
		</tr>
	</thead>
	<tbody>
		{#each sources as s (s.name)}
			<tr><th scope="row">{s.name}</th><td>{s.used}</td><td>{s.terms}</td></tr>
		{/each}
	</tbody>
</table>

{#if manifestState.manifest}
	<p class="fresh">
		Latest data published {manifestState.manifest.generatedAt
			.replace('T', ' ')
			.replace('Z', ' UTC')}.
	</p>
{/if}

<style>
	table {
		width: 100%;
		border-collapse: collapse;
		font-size: 0.9rem;
	}
	th,
	td {
		padding: 0.55rem 0.6rem;
		text-align: left;
		border-bottom: 1px solid var(--terrain-line);
		vertical-align: top;
	}
	thead th {
		color: var(--text-2);
		font-weight: 500;
	}
	tbody th {
		font-weight: 500;
	}
	.fresh {
		color: var(--text-2);
		font-size: 0.85rem;
	}
	.sr {
		position: absolute;
		width: 1px;
		height: 1px;
		overflow: hidden;
		clip: rect(0 0 0 0);
	}
</style>

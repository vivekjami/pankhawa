<script lang="ts">
	import DataCredits from '$lib/ui/DataCredits.svelte';
</script>

<svelte:head>
	<title>Data and credits — Pankhawa</title>
</svelte:head>

<article class="page">
	<h1>Data and credits</h1>
	<p>
		Pankhawa only exists because these organisations share their data openly. Outputs derived from
		eBird data are non-commercial.
	</p>
	<DataCredits />
</article>

<style>
	.page {
		max-width: 46rem;
		margin: 0 auto;
		padding: 5rem 1.25rem 3rem;
		line-height: 1.55;
	}
	h1 {
		font-family: var(--font-display);
		font-weight: 600;
	}
	p {
		color: var(--text-2);
	}
</style>

<script lang="ts">
	import MapView from '$lib/map/MapView.svelte';
	import Legend from '$lib/ui/Legend.svelte';
</script>

<svelte:head>
	<title>Pankhawa — wings on the wind</title>
	<meta
		name="description"
		content="A free, open-source, ad-free map of how wind drives bird migration across India and the Central Asian Flyway."
	/>
</svelte:head>

<div class="stage">
	<MapView />
	<Legend />
</div>

<style>
	.stage {
		position: fixed;
		inset: 0;
	}
</style>

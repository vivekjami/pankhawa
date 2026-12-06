<svelte:head>
	<title>Pankhawa — wings on the wind</title>
	<meta
		name="description"
		content="A free, open-source, ad-free map of how wind drives bird migration across India and the Central Asian Flyway."
	/>
</svelte:head>

<main>
	<h1>Pankhawa <span lang="hi">पंखहवा</span></h1>
	<p class="tag">Wings on the wind</p>
	<p>Pankhawa — coming for spring migration 2027</p>
</main>

<style>
	main {
		min-height: 100vh;
		display: grid;
		place-content: center;
		gap: 0.5rem;
		padding: 2rem;
		text-align: center;
	}
	h1 {
		margin: 0;
		font-family: var(--font-display);
		font-size: clamp(2.2rem, 8vw, 4rem);
		color: var(--wind-fast);
	}
	h1 span {
		color: var(--bird-light);
		font-size: 0.6em;
	}
	.tag {
		margin: 0;
		color: var(--wind-slow);
		letter-spacing: 0.12em;
		text-transform: uppercase;
		font-size: 0.85rem;
	}
	p:last-child {
		color: var(--text-2);
	}
</style>

<script lang="ts">
	import { page } from '$app/state';
	import { resolve } from '$app/paths';

	const links = [
		{ href: resolve('/data'), label: 'Data' },
		{ href: resolve('/about'), label: 'About' }
	];
</script>

<header class="bar">
	<a class="brand" href={resolve('/')} aria-label="Pankhawa, home">
		<span class="name">Pankhawa</span>
		<span class="hi" lang="hi" aria-hidden="true">पंखहवा</span>
	</a>
	<nav aria-label="Main">
		<ul>
			{#each links as l (l.href)}
				<li>
					<a href={l.href} aria-current={page.url.pathname.startsWith(l.href) ? 'page' : undefined}>
						{l.label}
					</a>
				</li>
			{/each}
		</ul>
	</nav>
</header>

<style>
	.bar {
		position: absolute;
		inset: 0 0 auto 0;
		z-index: 20;
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 1rem;
		padding: 0.6rem 1rem;
		background: linear-gradient(to bottom, rgba(7, 11, 20, 0.85), rgba(7, 11, 20, 0));
		pointer-events: none;
	}
	.bar > * {
		pointer-events: auto;
	}
	.brand {
		display: flex;
		align-items: baseline;
		gap: 0.5rem;
		color: var(--text);
		text-decoration: none;
	}
	.name {
		font-family: var(--font-display);
		font-weight: 600;
		font-size: 1.15rem;
		letter-spacing: 0.01em;
	}
	.hi {
		color: var(--bird-light);
		font-size: 0.9rem;
	}
	ul {
		display: flex;
		gap: 0.25rem;
		margin: 0;
		padding: 0;
		list-style: none;
	}
	nav a {
		display: block;
		padding: 0.4rem 0.75rem;
		border-radius: var(--radius);
		color: var(--text-2);
		text-decoration: none;
		font-size: 0.9rem;
	}
	nav a:hover,
	nav a[aria-current='page'] {
		color: var(--text);
		background: var(--glass);
	}
	a:focus-visible {
		outline: 2px solid var(--wind-slow);
		outline-offset: 2px;
	}
</style>

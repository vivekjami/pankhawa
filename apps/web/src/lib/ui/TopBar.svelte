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
		<svg class="mark" viewBox="0 0 32 32" aria-hidden="true">
			<path class="air" d="M3 20c6-6 12-6 18 0s8 2 8 2" />
			<path class="air dim" d="M3 26c5-4 10-4 15 0" />
			<path class="wing" d="M8 15c3-7 9-10 16-10-3 2-5 5-6 9 3-1 6-1 9 0-6 1-12 3-19 1z" />
		</svg>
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
		height: 3.6rem;
		box-sizing: border-box;
		background: linear-gradient(to bottom, rgba(7, 11, 20, 0.9), rgba(7, 11, 20, 0));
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
	.mark {
		width: 1.9rem;
		height: 1.9rem;
		align-self: center;
		filter: drop-shadow(0 0 6px rgba(92, 225, 230, 0.45));
	}
	.mark .air {
		fill: none;
		stroke: var(--wind-slow);
		stroke-width: 2;
		stroke-linecap: round;
		stroke-dasharray: 30;
		animation: flow 3.5s linear infinite;
	}
	.mark .dim {
		opacity: 0.5;
		animation-duration: 5s;
	}
	.mark .wing {
		fill: var(--bird-light);
	}
	@keyframes flow {
		from {
			stroke-dashoffset: 60;
		}
		to {
			stroke-dashoffset: 0;
		}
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
	@media (max-width: 640px) {
		.hi {
			display: none;
		}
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

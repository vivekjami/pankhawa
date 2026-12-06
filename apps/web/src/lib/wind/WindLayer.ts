/**
 * Particle wind layer (ARCHITECTURE §11.5). Spike S1 decision: a 2D canvas overlay that
 * advects particles on the CPU and projects them with map.project(), so it works unchanged
 * on the globe and on Mercator. See docs/adr/012-wind-layer-canvas.md.
 */
import type { Map } from 'maplibre-gl';
import { BlendedWind } from './field';
import { TAIL_COLORS, TAIL_COLORS_CB, tail, tailBucket, type Heading } from './tailwind';
import { Particles, TIER_COUNTS, speedColor, type Tier } from './particles';

const BUCKETS = 8;
const FADE = 0.955; // trail memory per frame: longer trails read as flowing streaks
/** On-screen drift: pixels per second for each m/s of wind, the same at every zoom. */
const PX_PER_MS = 3;
const MIN_FPS = 30;
/** Line width by speed bucket: calm air is a hairline, a jet is a bold streak. */
const WIDTHS = Array.from({ length: BUCKETS }, (_, i) => 0.7 + (i / (BUCKETS - 1)) * 1.6);

export class WindLayer {
	private canvas: HTMLCanvasElement;
	private ctx: CanvasRenderingContext2D;
	private particles: Particles;
	private prevX: Float32Array;
	private prevY: Float32Array;
	private raf = 0;
	private last = 0;
	private slow = 0;
	private wind: BlendedWind | null = null;
	private reduced: boolean;
	private colors = Array.from({ length: BUCKETS }, (_, i) =>
		speedColor(((i + 0.5) / BUCKETS) * 25, 0.45 + (0.55 * i) / (BUCKETS - 1))
	);
	private heading: Heading | null = null;
	private colorBlind = false;
	onTierChange?: (t: Tier) => void;

	constructor(
		private map: Map,
		public tier: Tier
	) {
		this.canvas = document.createElement('canvas');
		this.canvas.className = 'wind-canvas';
		this.canvas.setAttribute('aria-hidden', 'true');
		Object.assign(this.canvas.style, {
			position: 'absolute',
			inset: '0',
			width: '100%',
			height: '100%',
			pointerEvents: 'none',
			// a soft glow around every streak; cheap because the GPU composites it
			filter: tier === 'low' ? '' : 'drop-shadow(0 0 2px rgba(92, 225, 230, 0.55))'
		});
		map.getContainer().appendChild(this.canvas);
		this.ctx = this.canvas.getContext('2d')!;
		this.reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
		const n = TIER_COUNTS[tier];
		this.particles = new Particles(n);
		this.prevX = new Float32Array(n).fill(NaN);
		this.prevY = new Float32Array(n).fill(NaN);
		this.resize();
		map.on('resize', () => this.resize());
		map.on('move', () => this.clear());
		map.on('moveend', () => {
			this.fitToView();
			if (this.reduced) this.drawStatic();
		});
		this.fitToView();
		this.raf = requestAnimationFrame(this.frame);
	}

	/** New wind. Trails are kept, so playback and scrubbing look continuous. */
	setWind(w: BlendedWind, fresh = false): void {
		this.wind = w;
		if (fresh) {
			this.clear();
			this.scatter();
		}
		if (this.reduced) this.drawStatic();
	}

	/**
	 * Simulated seconds per real second, so a wind of 1 m/s moves PX_PER_MS pixels a second
	 * on screen: metres per pixel at the map centre (512 px tiles) times the pixel speed.
	 */
	private timeScale(): number {
		const lat = this.map.getCenter().lat;
		const mPerPx = (78271.517 * Math.cos((lat * Math.PI) / 180)) / Math.pow(2, this.map.getZoom());
		return PX_PER_MS * mPerPx;
	}

	/** Particles are born only where you are looking, so every one of them is seen. */
	private fitToView(): void {
		const b = this.map.getBounds();
		let w = b.getWest();
		let e = b.getEast();
		if (e - w >= 360 || this.map.getZoom() < 2) {
			w = -180;
			e = 180;
		}
		const s = Math.max(-85, b.getSouth());
		const n = Math.min(85, b.getNorth());
		this.particles.bounds = [w, s, e, n];
		this.scatter();
	}

	private scatter(): void {
		const p = this.particles;
		for (let i = 0; i < p.count; i++) {
			p.respawn(i);
			p.age[i] = Math.floor(Math.random() * p.maxAge);
		}
		this.prevX.fill(NaN);
	}

	/** Colour by tailwind along `h`, or by speed when null. */
	setTailwind(h: Heading | null, colorBlind = false): void {
		this.heading = h;
		this.colorBlind = colorBlind;
		this.clear();
	}

	private bucketOf(p: Particles, i: number): number {
		if (this.heading) return tailBucket(tail(p.u[i], p.v[i], this.heading));
		return Math.min(BUCKETS - 1, Math.floor((p.speed[i] / 25) * BUCKETS));
	}

	private colorOf(b: number): string {
		if (!this.heading) return this.colors[b];
		return (this.colorBlind ? TAIL_COLORS_CB : TAIL_COLORS)[b];
	}

	setVisible(v: boolean): void {
		this.canvas.style.display = v ? '' : 'none';
	}

	destroy(): void {
		cancelAnimationFrame(this.raf);
		this.canvas.remove();
	}

	private resize(): void {
		const dpr = Math.min(devicePixelRatio || 1, 2);
		const { clientWidth: w, clientHeight: h } = this.map.getContainer();
		this.canvas.width = w * dpr;
		this.canvas.height = h * dpr;
		this.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
		this.clear();
	}

	private clear(): void {
		this.ctx.clearRect(0, 0, this.canvas.width, this.canvas.height);
		this.prevX.fill(NaN);
	}

	/** Is this lon/lat on the visible hemisphere? (Only matters on the globe.) */
	private visible(lon: number, lat: number, cLon: number, cLat: number): boolean {
		const r = Math.PI / 180;
		const d =
			Math.sin(lat * r) * Math.sin(cLat * r) +
			Math.cos(lat * r) * Math.cos(cLat * r) * Math.cos((lon - cLon) * r);
		return d > 0.05;
	}

	private frame = (now: number): void => {
		this.raf = requestAnimationFrame(this.frame);
		const dt = this.last ? Math.min((now - this.last) / 1000, 0.1) : 1 / 60;
		this.last = now;
		this.watchFps(dt);
		if (!this.wind || this.reduced || this.canvas.style.display === 'none') return;

		const { ctx, particles: p, map } = this;
		const w = this.canvas.clientWidth;
		const h = this.canvas.clientHeight;
		// fade old trails
		ctx.globalCompositeOperation = 'destination-out';
		// time-based, so trails are the same length at 30 fps and at 120 fps
		ctx.fillStyle = `rgba(0,0,0,${(1 - Math.pow(FADE, dt * 60)).toFixed(4)})`;
		ctx.fillRect(0, 0, w, h);
		ctx.globalCompositeOperation = 'source-over';

		// same on-screen speed at every zoom
		p.step(this.wind, dt, this.timeScale());

		const c = map.getCenter();
		const globe = map.getProjection()?.type === 'globe';
		const paths = Array.from({ length: BUCKETS }, () => new Path2D());
		for (let i = 0; i < p.count; i++) {
			if (p.age[i] === 0) {
				this.prevX[i] = NaN;
				continue;
			}
			if (globe && !this.visible(p.lon[i], p.lat[i], c.lng, c.lat)) {
				this.prevX[i] = NaN;
				continue;
			}
			const pt = map.project([p.lon[i], p.lat[i]]);
			if (pt.x >= 0 && pt.x <= w && pt.y >= 0 && pt.y <= h && !Number.isNaN(this.prevX[i])) {
				const b = this.bucketOf(p, i);
				paths[b].moveTo(this.prevX[i], this.prevY[i]);
				paths[b].lineTo(pt.x, pt.y);
			}
			this.prevX[i] = pt.x;
			this.prevY[i] = pt.y;
		}
		ctx.lineCap = 'round';
		// additive blending: where streaks bunch up (jets, convergence) they glow brighter
		ctx.globalCompositeOperation = 'lighter';
		for (let b = 0; b < BUCKETS; b++) {
			ctx.lineWidth = this.heading ? 1.3 : WIDTHS[b];
			ctx.strokeStyle = this.colorOf(b);
			ctx.stroke(paths[b]);
		}
		ctx.globalCompositeOperation = 'source-over';
	};

	/** Reduced motion: a still picture of streamlines. */
	private drawStatic(): void {
		if (!this.wind) return;
		const { ctx, map } = this;
		this.clear();
		const seeds = new Particles(
			Math.min(3000, this.particles.count),
			Math.random,
			[-180, -85, 180, 85],
			1e9
		);
		const c = map.getCenter();
		const globe = map.getProjection()?.type === 'globe';
		const zoomScale = this.timeScale();
		const w = this.canvas.clientWidth;
		const h = this.canvas.clientHeight;
		const paths = Array.from({ length: BUCKETS }, () => new Path2D());
		const px = new Float32Array(seeds.count);
		const py = new Float32Array(seeds.count);
		px.fill(NaN);
		for (let s = 0; s < 14; s++) {
			seeds.step(this.wind, 1 / 5, zoomScale);
			for (let i = 0; i < seeds.count; i++) {
				if (globe && !this.visible(seeds.lon[i], seeds.lat[i], c.lng, c.lat)) {
					px[i] = NaN;
					continue;
				}
				const pt = map.project([seeds.lon[i], seeds.lat[i]]);
				if (!Number.isNaN(px[i]) && pt.x >= 0 && pt.x <= w && pt.y >= 0 && pt.y <= h) {
					const b = this.bucketOf(seeds, i);
					paths[b].moveTo(px[i], py[i]);
					paths[b].lineTo(pt.x, pt.y);
				}
				px[i] = pt.x;
				py[i] = pt.y;
			}
		}
		ctx.lineWidth = 1;
		ctx.globalAlpha = 0.6;
		for (let b = 0; b < BUCKETS; b++) {
			ctx.strokeStyle = this.colorOf(b);
			ctx.stroke(paths[b]);
		}
		ctx.globalAlpha = 1;
	}

	/** Drop a tier if the frame rate stays under MIN_FPS for ~2 s. */
	private watchFps(dt: number): void {
		if (dt > 1 / MIN_FPS) this.slow += dt;
		else this.slow = Math.max(0, this.slow - dt);
		if (this.slow > 2 && this.tier !== 'low') {
			this.slow = 0;
			this.setTier(this.tier === 'desktop' ? 'mobile' : 'low');
		}
	}

	setTier(t: Tier): void {
		this.tier = t;
		const n = TIER_COUNTS[t];
		this.particles = new Particles(n, Math.random, this.particles.bounds);
		this.prevX = new Float32Array(n).fill(NaN);
		this.prevY = new Float32Array(n).fill(NaN);
		this.onTierChange?.(t);
	}
}

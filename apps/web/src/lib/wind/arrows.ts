/**
 * Direction arrows: a quiet grid of arrows over the particles, so which way the wind blows is
 * readable in a still frame too. Each arrow points where the air is going; longer and brighter
 * means stronger.
 */
import type { Map } from 'maplibre-gl';
import type { BlendedWind } from './field';

const SPACING = 64; // px between arrows
const MAX_LEN = 26; // px, reached at 25 m/s

export class WindArrows {
	private canvas = document.createElement('canvas');
	private ctx: CanvasRenderingContext2D;
	private wind: BlendedWind | null = null;
	private on = true;
	private queued = 0;
	private last = 0;

	constructor(private map: Map) {
		this.canvas.className = 'wind-arrows';
		this.canvas.setAttribute('aria-hidden', 'true');
		Object.assign(this.canvas.style, {
			position: 'absolute',
			inset: '0',
			width: '100%',
			height: '100%',
			pointerEvents: 'none'
		});
		map.getContainer().appendChild(this.canvas);
		this.ctx = this.canvas.getContext('2d')!;
		map.on('resize', () => this.request(true));
		map.on('move', () => this.request(true));
		this.request(true);
	}

	set(w: BlendedWind): void {
		this.wind = w;
		this.request();
	}

	setVisible(on: boolean): void {
		this.on = on;
		this.canvas.style.display = on ? '' : 'none';
		if (on) this.request(true);
	}

	destroy(): void {
		cancelAnimationFrame(this.queued);
		this.canvas.remove();
	}

	/** One draw per frame at most; wind-only changes (playback) at most every 200 ms. */
	private request(now = false): void {
		if (this.queued) return;
		if (!now && performance.now() - this.last < 200) {
			this.queued = requestAnimationFrame(() => {
				this.queued = 0;
				this.request();
			});
			return;
		}
		this.queued = requestAnimationFrame(() => {
			this.queued = 0;
			this.draw();
		});
	}

	private draw(): void {
		this.last = performance.now();
		const { ctx, map } = this;
		const dpr = Math.min(devicePixelRatio || 1, 2);
		const { clientWidth: w, clientHeight: h } = map.getContainer();
		if (this.canvas.width !== w * dpr || this.canvas.height !== h * dpr) {
			this.canvas.width = w * dpr;
			this.canvas.height = h * dpr;
		}
		ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
		ctx.clearRect(0, 0, w, h);
		const wind = this.wind;
		if (!wind || !this.on) return;

		const uv = new Float32Array(2);
		const globe = map.getProjection()?.type === 'globe';
		const c = map.getCenter();
		ctx.lineCap = 'round';
		ctx.lineJoin = 'round';
		// offset alternate rows, so the grid does not read as a rigid lattice
		for (let row = 0, y = SPACING / 2; y < h; row++, y += SPACING) {
			for (let x = row % 2 ? SPACING : SPACING / 2; x < w; x += SPACING) {
				const ll = map.unproject([x, y]);
				if (globe && !onFront(ll.lng, ll.lat, c.lng, c.lat)) continue;
				// off the globe, unproject clamps to the edge: keep only points that map back to themselves
				const back = map.project(ll);
				if (Math.abs(back.x - x) > 2 || Math.abs(back.y - y) > 2) continue;
				if (!wind.sample(ll.lng, ll.lat, uv)) continue;
				const speed = Math.hypot(uv[0], uv[1]);
				if (speed < 0.5) continue;
				// screen direction: project a point a little downwind
				const step = 0.05;
				const cos = Math.max(0.1, Math.cos((ll.lat * Math.PI) / 180));
				const ahead = map.project([
					ll.lng + (uv[0] / speed) * (step / cos),
					ll.lat + (uv[1] / speed) * step
				]);
				let dx = ahead.x - x;
				let dy = ahead.y - y;
				const d = Math.hypot(dx, dy);
				if (!d) continue;
				dx /= d;
				dy /= d;
				const len = 9 + Math.min(1, speed / 25) * (MAX_LEN - 9);
				const alpha = 0.35 + 0.5 * Math.min(1, speed / 20);
				const tx = x + (dx * len) / 2;
				const ty = y + (dy * len) / 2;
				const head = 4 + len * 0.12;
				ctx.beginPath();
				ctx.moveTo(x - (dx * len) / 2, y - (dy * len) / 2);
				ctx.lineTo(tx, ty);
				ctx.moveTo(tx - dx * head - dy * head * 0.7, ty - dy * head + dx * head * 0.7);
				ctx.lineTo(tx, ty);
				ctx.lineTo(tx - dx * head + dy * head * 0.7, ty - dy * head - dx * head * 0.7);
				// dark outline first, so arrows read on bright streaks and on dark sea alike
				ctx.strokeStyle = 'rgba(4, 10, 20, 0.55)';
				ctx.lineWidth = 3.4;
				ctx.stroke();
				ctx.strokeStyle = `rgba(240, 252, 255, ${alpha.toFixed(2)})`;
				ctx.lineWidth = 1.5;
				ctx.stroke();
			}
		}
	}
}

function onFront(lon: number, lat: number, cLon: number, cLat: number): boolean {
	const r = Math.PI / 180;
	return (
		Math.sin(lat * r) * Math.sin(cLat * r) +
			Math.cos(lat * r) * Math.cos(cLat * r) * Math.cos((lon - cLon) * r) >
		0.1
	);
}

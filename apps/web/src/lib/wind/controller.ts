/** Glue between manifest, time and level, and the particle layer. */
import type { Map } from 'maplibre-gl';
import type { Manifest, WindMeta } from '$lib/data/types';
import { BlendedWind, type WindField } from './field';
import { loadFrame, loadMeta, type GridName } from './frames';
import { bracket } from './time';
import type { WindLayer } from './WindLayer';

export class WindController {
	private metas = new NativeMap<string, Promise<WindMeta>>();
	private token = 0;
	private ms = 0;
	private level = 'sfc';

	constructor(
		private map: Map,
		private layer: WindLayer,
		private base: string,
		private manifest: Manifest
	) {
		map.on('zoomend', () => void this.refresh());
	}

	private get frames() {
		return this.manifest.wind.frames;
	}

	setManifest(m: Manifest): void {
		this.manifest = m;
		void this.refresh();
	}

	setTime(ms: number): void {
		this.ms = ms;
		void this.refresh();
	}

	setLevel(level: string): void {
		this.level = level;
		void this.refresh();
	}

	private grid(): GridName {
		// G1 is global but coarse; R25 is sharp over South Asia
		return this.map.getZoom() < 3.4 ? 'g1' : 'r25';
	}

	private meta(run: string): Promise<WindMeta> {
		let p = this.metas.get(run);
		if (!p) {
			p = loadMeta(this.base, run);
			p.catch(() => this.metas.delete(run));
			this.metas.set(run, p);
		}
		return p;
	}

	private async field(valid: string, grid: GridName): Promise<WindField> {
		const f = this.frames.find((x) => x.valid === valid);
		if (!f) throw new Error(`no frame ${valid}`);
		return loadFrame(this.base, f.run, await this.meta(f.run), grid, this.level, valid);
	}

	async refresh(): Promise<void> {
		const my = ++this.token;
		const br = bracket(
			this.frames.map((f) => f.valid),
			this.ms
		);
		if (!br) return;
		try {
			const grid = this.grid();
			const [a, b] = await Promise.all([this.field(br.a, grid), this.field(br.b, grid)]);
			if (my !== this.token) return; // a newer request superseded this one
			this.layer.setWind(new BlendedWind(a, b, br.t));
		} catch (e) {
			if (my === this.token) console.warn('wind frame failed', e);
		}
	}
}

// maplibre's `Map` type shadows the built-in, so keep a handle on the built-in
const NativeMap = globalThis.Map;

/** Particle state and stepping (pure, no DOM). Positions are lon/lat degrees. */
import type { BlendedWind } from './field';

/** Particles live only in the current view (see WindLayer.fitToView), so fewer are needed. */
export const TIER_COUNTS = { desktop: 14000, mobile: 7000, low: 3000 } as const;
export type Tier = keyof typeof TIER_COUNTS;

/** Metres per degree of latitude. */
const M_PER_DEG = 111_320;

export class Particles {
	readonly lon: Float32Array;
	readonly lat: Float32Array;
	readonly age: Float32Array;
	readonly speed: Float32Array;
	readonly u: Float32Array;
	readonly v: Float32Array;

	constructor(
		readonly count: number,
		private rand: () => number = Math.random,
		/** [west, south, east, north] where particles are born. */
		public bounds: [number, number, number, number] = [-180, -85, 180, 85],
		readonly maxAge = 90
	) {
		this.lon = new Float32Array(count);
		this.lat = new Float32Array(count);
		this.age = new Float32Array(count);
		this.speed = new Float32Array(count);
		this.u = new Float32Array(count);
		this.v = new Float32Array(count);
		for (let i = 0; i < count; i++) {
			this.respawn(i);
			this.age[i] = Math.floor(this.rand() * maxAge); // desynchronise
		}
	}

	respawn(i: number): void {
		const [w, s, e, n] = this.bounds;
		this.lon[i] = w + this.rand() * (e - w);
		this.lat[i] = s + this.rand() * (n - s);
		this.age[i] = 0;
	}

	/**
	 * Advance by `seconds` of wall time. `timeScale` is simulated seconds per real second,
	 * so a 10 m/s wind moves ~ timeScale*10 m per second. Particles that leave the grid or
	 * grow old are reborn.
	 */
	step(wind: BlendedWind, seconds: number, timeScale: number): void {
		const uv = new Float32Array(2);
		const dt = seconds * timeScale;
		for (let i = 0; i < this.count; i++) {
			this.age[i]++;
			if (this.age[i] > this.maxAge || !wind.sample(this.lon[i], this.lat[i], uv)) {
				this.respawn(i);
				continue;
			}
			const cos = Math.max(0.05, Math.cos((this.lat[i] * Math.PI) / 180));
			this.lon[i] += (uv[0] * dt) / (M_PER_DEG * cos);
			this.lat[i] += (uv[1] * dt) / M_PER_DEG;
			this.speed[i] = Math.hypot(uv[0], uv[1]);
			this.u[i] = uv[0];
			this.v[i] = uv[1];
			if (this.lon[i] > 180) this.lon[i] -= 360;
			else if (this.lon[i] < -180) this.lon[i] += 360;
			if (this.lat[i] > 85 || this.lat[i] < -85) this.respawn(i);
		}
	}
}

/** Pick a tier from device hints. A frame-time probe can lower it later (see WindLayer). */
export function pickTier(env: {
	width: number;
	saveData?: boolean;
	cores?: number;
	memory?: number;
}): Tier {
	if (env.saveData || (env.memory !== undefined && env.memory <= 2) || (env.cores ?? 8) <= 2)
		return 'low';
	return env.width < 800 ? 'mobile' : 'desktop';
}

/** Speed (m/s) to colour: #5CE1E6 (slow) to #E8FDFF (fast), saturating at 25 m/s. */
export function speedColor(speed: number, alpha = 1): string {
	const t = Math.min(1, speed / 25);
	const a = [0x5c, 0xe1, 0xe6];
	const b = [0xe8, 0xfd, 0xff];
	const c = a.map((v, k) => Math.round(v + (b[k] - v) * t));
	return alpha >= 1 ? `rgb(${c[0]},${c[1]},${c[2]})` : `rgba(${c[0]},${c[1]},${c[2]},${alpha})`;
}

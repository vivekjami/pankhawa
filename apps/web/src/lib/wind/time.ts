/** Valid-time helpers: '20261206T12Z' <-> epoch ms, and frame bracketing for blending. */

export function parseValid(v: string): number {
	const m = /^(\d{4})(\d{2})(\d{2})T(\d{2})Z$/.exec(v);
	if (!m) throw new Error(`bad valid time: ${v}`);
	return Date.UTC(+m[1], +m[2] - 1, +m[3], +m[4]);
}

export function formatValid(ms: number): string {
	const d = new Date(ms);
	const p = (n: number) => String(n).padStart(2, '0');
	return `${d.getUTCFullYear()}${p(d.getUTCMonth() + 1)}${p(d.getUTCDate())}T${p(d.getUTCHours())}Z`;
}

export interface Bracket {
	a: string;
	b: string;
	/** 0 = a, 1 = b */
	t: number;
}

/** The two frames around `ms` and the blend weight. Clamps outside the range. `valids` sorted. */
export function bracket(valids: string[], ms: number): Bracket | null {
	if (valids.length === 0) return null;
	const times = valids.map(parseValid);
	if (ms <= times[0]) return { a: valids[0], b: valids[0], t: 0 };
	const last = valids.length - 1;
	if (ms >= times[last]) return { a: valids[last], b: valids[last], t: 0 };
	let i = 0;
	while (times[i + 1] <= ms) i++;
	return { a: valids[i], b: valids[i + 1], t: (ms - times[i]) / (times[i + 1] - times[i]) };
}

/** Frame closest to `ms`. */
export function nearest(valids: string[], ms: number): string | null {
	let best: string | null = null;
	let bd = Infinity;
	for (const v of valids) {
		const d = Math.abs(parseValid(v) - ms);
		if (d < bd) {
			bd = d;
			best = v;
		}
	}
	return best;
}

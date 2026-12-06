import { bracket, parseValid } from '$lib/wind/time';

/** One global time (A§11.4): selected valid time and whether it is playing. */
class TimeState {
	ms = $state(0);
	playing = $state(false);
	level = $state('sfc');
	private timer = 0;

	/** Hours of data time per real second while playing. */
	static HOURS_PER_SECOND = 3;

	setRange(valids: string[], preferred?: string): void {
		if (!valids.length) return;
		const first = parseValid(valids[0]);
		const last = parseValid(valids[valids.length - 1]);
		if (preferred) this.ms = parseValid(preferred);
		else this.ms = Math.min(Math.max(Date.now(), first), last);
		this.ms = bracket(valids, this.ms) ? this.ms : first;
	}

	play(min: number, max: number): void {
		this.pause();
		this.playing = true;
		let prev = performance.now();
		const tick = (now: number) => {
			if (!this.playing) return;
			this.ms += ((now - prev) / 1000) * TimeState.HOURS_PER_SECOND * 3_600_000;
			prev = now;
			if (this.ms >= max) this.ms = min;
			this.timer = requestAnimationFrame(tick);
		};
		this.timer = requestAnimationFrame(tick);
	}

	pause(): void {
		this.playing = false;
		cancelAnimationFrame(this.timer);
	}
}

export const timeState = new TimeState();

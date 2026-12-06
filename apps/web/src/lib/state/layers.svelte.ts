import type { Layer } from './urlState';

/** Which map layers are on (mirrors the `layers` URL parameter). */
class LayerState {
	on = $state<Layer[]>(['wind', 'birds', 'outlook', 'tracks']);
	/** Direction arrows over the wind particles. */
	arrows = $state(true);
	/** Colour wind by tailwind for migrants instead of by speed. */
	tailwind = $state(false);
	colorBlind = $state(false);
	has(l: Layer): boolean {
		return this.on.includes(l);
	}
	toggle(l: Layer): void {
		this.on = this.has(l) ? this.on.filter((x) => x !== l) : [...this.on, l];
	}
}
export const layerState = new LayerState();

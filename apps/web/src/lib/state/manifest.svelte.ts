import { DATA_BASE } from '$lib/config';
import { ageHours, isStale, loadManifest } from '$lib/data/manifest';
import type { Manifest } from '$lib/data/types';

/** The sample tree is a fixed snapshot, so it is never "stale". */
const IS_SAMPLE = DATA_BASE.startsWith('/sample');

class ManifestState {
	manifest = $state<Manifest | null>(null);
	error = $state<string | null>(null);
	now = $state(Date.now());

	isSample = IS_SAMPLE;

	stale = $derived(!IS_SAMPLE && this.manifest !== null && isStale(this.manifest, this.now));
	age = $derived(this.manifest ? ageHours(this.manifest, this.now) : 0);

	async load(fetchFn: typeof fetch = fetch): Promise<void> {
		try {
			this.manifest = await loadManifest(DATA_BASE, fetchFn);
			this.error = null;
		} catch (e) {
			// keep showing the last good manifest if we have one
			this.error = e instanceof Error ? e.message : String(e);
		}
		this.now = Date.now();
	}
}

export const manifestState = new ManifestState();

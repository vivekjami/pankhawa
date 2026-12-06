/**
 * The night basemap style (ARCHITECTURE §11.7, P1-MAP-02).
 *
 * Built at runtime from the Protomaps layer generator and our design tokens, so the city labels
 * can follow the visitor's language. `pnpm gen:style` writes the same style for English to
 * infra/tiles/night-style.json.
 *
 * Rules: cyan is only for air and amber only for birds, so the basemap uses neither. It stays
 * a calm deep blue-black with faint terrain lines.
 */
import { layers, DARK, type Flavor } from '@protomaps/basemaps';
import type { LayerSpecification, StyleSpecification } from 'maplibre-gl';

/** Tokens from tokens.css (kept in sync by a test). */
export const TOKENS = {
	night: '#070b14',
	land: '#0f1726',
	terrainLine: '#1e2a40',
	text: '#e6ecf5',
	text2: '#8a96ad'
} as const;

// Slightly lifted variants, derived from the tokens so the map reads as one palette.
const LAND_LIT = '#131d30'; // urban areas
const BORDER = '#2a3a57'; // country borders need to be visible
const RIVER = '#10263a'; // faint, deep blue: not the cyan reserved for air
const COAST_COLOUR = '#263754'; // coastlines: faintly lit, brighter than terrain lines

/** Faint coastline: the edge of every water polygon, lit just above the land. */
const COAST: LayerSpecification = {
	id: 'water_coast',
	type: 'line',
	source: 'protomaps',
	'source-layer': 'water',
	paint: {
		'line-color': COAST_COLOUR,
		'line-width': ['interpolate', ['linear'], ['zoom'], 0, 0.4, 6, 0.9, 10, 1.4],
		'line-opacity': 0.9
	}
};

function buildFlavor(): Flavor {
	const f: Record<string, unknown> = { ...DARK };
	for (const [key, value] of Object.entries(DARK)) {
		if (typeof value !== 'string') continue;
		if (key === 'background') f[key] = TOKENS.night;
		else if (key === 'earth') f[key] = TOKENS.land;
		else if (key === 'water') f[key] = TOKENS.night;
		else if (key === 'boundaries') f[key] = BORDER;
		else if (key.endsWith('_halo')) f[key] = TOKENS.night;
		else if (key === 'ocean_label') f[key] = TOKENS.text2;
		else if (key.endsWith('_label') || key === 'roads_label_major') f[key] = TOKENS.text2;
		else if (key === 'country_label') f[key] = TOKENS.text;
		else if (
			/casing|tunnel|bridges|minor|link|major|highway|railway|other|pier|runway|aerodrome/.test(key)
		)
			f[key] = TOKENS.terrainLine;
		else f[key] = TOKENS.land;
	}
	f.landcover = Object.fromEntries(
		Object.keys(DARK.landcover ?? {}).map((k) => [k, k === 'urban_area' ? LAND_LIT : TOKENS.land])
	);
	return f as unknown as Flavor;
}

/** Layers we keep: everything else (POIs, buildings, minor roads, shields) is noise at night. */
const DROP = /^(pois|buildings|address_label|roads_(?!highway$|major$)|landuse_(?!urban_green$))/;
const KEEP_ROADS = new Set(['roads_highway', 'roads_major']);

export interface NightStyleOptions {
	/** Base URL of the data host, for example `https://data.pankhawa.org` or `/sample`. */
	dataBase: string;
	lang?: string;
}

export function nightStyle({ dataBase, lang = 'en' }: NightStyleOptions): StyleSpecification {
	const base = dataBase.replace(/\/$/, '');
	const all = layers('protomaps', buildFlavor(), { lang }) as LayerSpecification[];
	const kept: LayerSpecification[] = all
		.filter((l) => !DROP.test(l.id) || KEEP_ROADS.has(l.id))
		.map((l) => tune(l));
	const at = kept.findIndex((l) => l.id === 'water');
	if (at >= 0) kept.splice(at + 1, 0, COAST);
	return {
		version: 8,
		name: 'Pankhawa night',
		// MapLibre requires an absolute sprite URL (relative `/sample` is resolved to the page origin)
		glyphs: `${absolute(base)}/tiles/fonts/{fontstack}/{range}.pbf`,
		sprite: `${absolute(base)}/tiles/sprites/night`,
		sources: {
			protomaps: {
				type: 'vector',
				url: `pmtiles://${absolute(base)}/tiles/southasia.pmtiles`,
				attribution:
					'<a href="https://protomaps.com">Protomaps</a> © <a href="https://openstreetmap.org">OpenStreetMap</a>'
			}
		},
		layers: kept
	};
}

/** PMTiles needs an absolute URL; `/sample` is resolved against the page origin in the browser. */
function absolute(base: string): string {
	if (/^https?:\/\//.test(base)) return base;
	const origin = typeof location !== 'undefined' ? location.origin : 'http://localhost:5173';
	return origin + base;
}

function tune(layer: LayerSpecification): LayerSpecification {
	if (layer.id === 'water_river' || layer.id === 'water_stream') {
		return { ...layer, paint: { ...layer.paint, 'line-color': RIVER } } as LayerSpecification;
	}
	if (KEEP_ROADS.has(layer.id)) {
		return { ...layer, minzoom: 6 } as LayerSpecification;
	}
	return layer;
}

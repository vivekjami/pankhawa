import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';
import { TOKENS, nightStyle } from './nightStyle';

const tokensCss = readFileSync(fileURLToPath(new URL('../tokens.css', import.meta.url)), 'utf8');

function colours(value: unknown, out: string[] = []): string[] {
	if (typeof value === 'string' && /^#[0-9a-f]{6}$/i.test(value)) out.push(value.toLowerCase());
	else if (Array.isArray(value)) value.forEach((v) => colours(v, out));
	else if (value && typeof value === 'object') Object.values(value).forEach((v) => colours(v, out));
	return out;
}

describe('nightStyle', () => {
	const style = nightStyle({ dataBase: 'https://data.example.org' });

	it('points glyphs, sprite and tiles at the data host', () => {
		expect(style.glyphs).toBe('https://data.example.org/tiles/fonts/{fontstack}/{range}.pbf');
		expect(style.sprite).toBe('https://data.example.org/tiles/sprites/night');
		expect(style.sources.protomaps).toMatchObject({
			type: 'vector',
			url: 'pmtiles://https://data.example.org/tiles/southasia.pmtiles'
		});
	});

	it('uses absolute sprite and glyph URLs even for a relative data base', () => {
		const s = nightStyle({ dataBase: '/sample' });
		expect(s.sprite).toMatch(/^https?:\/\/.+\/sample\/tiles\/sprites\/night$/);
		expect(s.glyphs).toMatch(/^https?:\/\/.+\/sample\/tiles\/fonts\//);
	});

	it('draws a faint coastline above the water fill', () => {
		const ids = style.layers.map((l) => l.id);
		expect(ids.indexOf('water_coast')).toBe(ids.indexOf('water') + 1);
	});

	it('has a background in the night token and only protomaps layers', () => {
		const bg = style.layers.find((l) => l.type === 'background');
		expect(bg && 'paint' in bg && bg.paint?.['background-color']).toBe(TOKENS.night);
		for (const l of style.layers) {
			if (l.type !== 'background') expect(l.source).toBe('protomaps');
		}
	});

	it('is calm: no POIs, buildings or minor roads', () => {
		const ids = style.layers.map((l) => l.id);
		expect(ids).not.toContain('pois');
		expect(ids).not.toContain('buildings');
		expect(ids).not.toContain('roads_minor');
		expect(ids).toContain('water_river');
		expect(ids).toContain('boundaries_country');
		expect(style.layers.length).toBeLessThan(40);
	});

	it('never uses the colours reserved for air and birds', () => {
		const reserved = ['wind-slow', 'wind-fast', 'bird-light', 'bird-heavy', 'tail', 'head'].map(
			(n) => new RegExp(`--${n}:\\s*(#[0-9a-f]{6})`, 'i').exec(tokensCss)?.[1].toLowerCase()
		);
		expect(reserved.every(Boolean)).toBe(true);
		const used = new Set(colours(style.layers));
		for (const r of reserved) expect(used.has(r as string)).toBe(false);
	});

	it('keeps TOKENS in sync with tokens.css', () => {
		const get = (n: string) => new RegExp(`--${n}:\\s*(#[0-9a-f]{6})`, 'i').exec(tokensCss)?.[1];
		expect(get('night')).toBe(TOKENS.night);
		expect(get('land')).toBe(TOKENS.land);
		expect(get('terrain-line')).toBe(TOKENS.terrainLine);
		expect(get('text')).toBe(TOKENS.text);
		expect(get('text-2')).toBe(TOKENS.text2);
	});

	it('switches label language', () => {
		const hi = JSON.stringify(nightStyle({ dataBase: '/sample', lang: 'hi' }).layers);
		expect(hi).toContain('name:hi');
		expect(JSON.stringify(style.layers)).not.toContain('name:hi');
	});

	it('resolves a relative data base for PMTiles', () => {
		const s = nightStyle({ dataBase: '/sample' });
		expect(JSON.stringify(s.sources)).toMatch(/pmtiles:\/\/http:\/\/localhost:5173\/sample\/tiles/);
	});
});

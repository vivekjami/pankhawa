import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';
import {
	B1_COLS,
	B1_ROWS,
	G1,
	GRIDS,
	O25,
	R25,
	S05,
	b1Block,
	cellId,
	formatCellId,
	latOfRow,
	lonOfCol,
	parseCellId,
	rcOfCellId,
	toRC
} from './grids';

interface Fixtures {
	grids: Record<string, { rows: number; cols: number }>;
	points: {
		grid: string;
		lat: number;
		lon: number;
		row: number | null;
		col: number | null;
		cellId: string | null;
	}[];
	b1Blocks: { row: number; col: number; block: [number, number] }[];
}

// data/reference/grid_fixtures.json, shared with pipeline/tests/test_grids.py
const fixtures: Fixtures = JSON.parse(
	readFileSync(
		fileURLToPath(new URL('../../../../../data/reference/grid_fixtures.json', import.meta.url)),
		'utf8'
	)
);

describe('grid sizes', () => {
	it('match ARCHITECTURE §5.1', () => {
		expect([G1.rows, G1.cols]).toEqual([181, 360]);
		expect([R25.rows, R25.cols]).toEqual([221, 281]);
		expect([O25.rows, O25.cols]).toEqual([161, 181]);
		expect(O25.rows * O25.cols).toBe(29141);
		expect([S05.rows, S05.cols]).toEqual([111, 141]);
	});
	it('match the shared fixtures', () => {
		for (const [name, size] of Object.entries(fixtures.grids)) {
			expect([GRIDS[name].rows, GRIDS[name].cols]).toEqual([size.rows, size.cols]);
		}
	});
});

describe('shared fixtures', () => {
	it('has 50 cases', () => {
		expect(fixtures.points.length + fixtures.b1Blocks.length).toBe(50);
	});
	it.each(fixtures.points)('$grid ($lat, $lon)', (p) => {
		const g = GRIDS[p.grid];
		const rc = toRC(g, p.lat, p.lon);
		if (p.row === null) {
			expect(rc).toBeNull();
			expect(cellId(g, p.lat, p.lon)).toBeNull();
		} else {
			expect(rc).toEqual([p.row, p.col]);
			expect(cellId(g, p.lat, p.lon)).toBe(p.cellId);
		}
	});
	it.each(fixtures.b1Blocks)('B1 ($row, $col)', (p) => {
		expect(b1Block(p.row, p.col)).toEqual(p.block);
	});
});

describe('cell ids', () => {
	it('formats like Python', () => {
		expect(formatCellId(19.5, 73.75)).toBe('+19.50+073.75');
		expect(formatCellId(0, 0)).toBe('+00.00+000.00');
		expect(formatCellId(-0, 5)).toBe('+00.00+005.00');
		expect(formatCellId(-33, -70.25)).toBe('-33.00-070.25');
		expect(formatCellId(90, -180)).toBe('+90.00-180.00');
	});
	it('round-trips every 7th O25 column', () => {
		for (let r = 0; r < O25.rows; r++) {
			for (let c = 0; c < O25.cols; c += 7) {
				expect(rcOfCellId(O25, cellIdOf(r, c))).toEqual([r, c]);
			}
		}
	});
	it('rejects garbage and off-grid ids', () => {
		expect(() => parseCellId('19.5,73.75')).toThrow();
		expect(() => rcOfCellId(S05, '+19.50+073.75')).toThrow(); // S05 spacing is 0.5
		expect(() => rcOfCellId(O25, '+50.00+073.75')).toThrow();
	});
});

describe('conventions', () => {
	it('row 0 is north, col 0 is west', () => {
		expect(latOfRow(O25, 0)).toBe(45);
		expect(latOfRow(O25, O25.rows - 1)).toBe(5);
		expect(lonOfCol(O25, 0)).toBe(55);
	});
	it('ties snap south and east', () => {
		expect(toRC(O25, 19.625, 73.875)).toEqual(toRC(O25, 19.5, 74.0));
	});
	it('B1 has 40 x 45 blocks and folds the last row/col', () => {
		expect([B1_ROWS, B1_COLS]).toEqual([40, 45]);
		expect(b1Block(160, 180)).toEqual([39, 44]);
	});
});

function cellIdOf(r: number, c: number): string {
	return formatCellId(latOfRow(O25, r), lonOfCol(O25, c));
}

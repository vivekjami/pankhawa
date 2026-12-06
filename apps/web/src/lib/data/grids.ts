/**
 * Grid definitions and cell-ID logic (ARCHITECTURE §5.1).
 *
 * TypeScript twin of pipeline/pankhawa/grids.py. Both are tested against
 * data/reference/grid_fixtures.json. If you change one, change the other.
 *
 * - Regular lat/lon grids; points sit on exact multiples of the spacing.
 * - Row 0 is the NORTHERNMOST row, column 0 the WESTERNMOST (PNG pixel order).
 * - Snapping rounds half UP in index space, so ties go to the southern row and eastern column.
 */

export interface Grid {
	readonly name: string;
	readonly south: number;
	readonly north: number;
	readonly west: number;
	readonly east: number;
	readonly step: number;
	readonly rows: number;
	readonly cols: number;
}

function makeGrid(
	name: string,
	south: number,
	north: number,
	west: number,
	east: number,
	step: number
): Grid {
	return {
		name,
		south,
		north,
		west,
		east,
		step,
		rows: Math.round((north - south) / step) + 1,
		cols: Math.round((east - west) / step) + 1
	};
}

export const G1 = makeGrid('G1', -90, 90, -180, 179, 1);
export const R25 = makeGrid('R25', 0, 55, 40, 110, 0.25);
export const O25 = makeGrid('O25', 5, 45, 55, 100, 0.25);
export const S05 = makeGrid('S05', 0, 55, 40, 110, 0.5);

export const GRIDS: Readonly<Record<string, Grid>> = { G1, R25, O25, S05 };

/** B1 pooling blocks over O25: 4 x 4 cells each; the last row/column fold into the last block. */
export const B1_ROWS = 40;
export const B1_COLS = 45;
const B1_FACTOR = 4;

export type RowCol = readonly [row: number, col: number];

export const latOfRow = (g: Grid, row: number): number => g.north - row * g.step;
export const lonOfCol = (g: Grid, col: number): number => g.west + col * g.step;

export function containsRC(g: Grid, row: number, col: number): boolean {
	return row >= 0 && row < g.rows && col >= 0 && col < g.cols;
}

/** Nearest grid point as [row, col], or null if outside the grid. */
export function toRC(g: Grid, lat: number, lon: number): RowCol | null {
	const row = Math.floor((g.north - lat) / g.step + 0.5);
	const col = Math.floor((lon - g.west) / g.step + 0.5);
	return containsRC(g, row, col) ? [row, col] : null;
}

/** `"{lat:+06.2f}{lon:+07.2f}"`, for example `+19.50+073.75`. */
export function formatCellId(lat: number, lon: number): string {
	return signed(lat, 2) + signed(lon, 3);
}

function signed(v: number, intDigits: number): string {
	// toFixed(2) on a value that is a multiple of 0.25 is exact; add 0 to drop a negative zero.
	const fixed = Math.abs(v + 0).toFixed(2);
	const [int, frac] = fixed.split('.');
	const sign = v + 0 < 0 ? '-' : '+';
	return `${sign}${int.padStart(intDigits, '0')}.${frac}`;
}

export function cellIdAt(g: Grid, row: number, col: number): string {
	if (!containsRC(g, row, col)) throw new RangeError(`(${row}, ${col}) is outside grid ${g.name}`);
	return formatCellId(latOfRow(g, row), lonOfCol(g, col));
}

export function cellId(g: Grid, lat: number, lon: number): string | null {
	const rc = toRC(g, lat, lon);
	return rc === null ? null : cellIdAt(g, rc[0], rc[1]);
}

const CELL_ID_RE = /^([+-]\d{2}\.\d{2})([+-]\d{3}\.\d{2})$/;

export function parseCellId(id: string): [lat: number, lon: number] {
	const m = CELL_ID_RE.exec(id);
	if (m === null) throw new Error(`malformed cell id: ${id}`);
	return [Number(m[1]), Number(m[2])];
}

/** Row and column of a cell ID that is exactly a point of grid `g`. */
export function rcOfCellId(g: Grid, id: string): RowCol {
	const [lat, lon] = parseCellId(id);
	const rc = toRC(g, lat, lon);
	if (rc === null || latOfRow(g, rc[0]) !== lat || lonOfCol(g, rc[1]) !== lon) {
		throw new Error(`${id} is not a cell of grid ${g.name}`);
	}
	return rc;
}

/** B1 block [row, col] containing O25 cell (row, col). */
export function b1Block(row: number, col: number): RowCol {
	if (!containsRC(O25, row, col)) throw new RangeError(`(${row}, ${col}) is outside O25`);
	return [
		Math.min(Math.floor(row / B1_FACTOR), B1_ROWS - 1),
		Math.min(Math.floor(col / B1_FACTOR), B1_COLS - 1)
	];
}

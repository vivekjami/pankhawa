"""Grid definitions and cell-ID logic (ARCHITECTURE §5.1).

This is the single Python home for lat/lon <-> row/col <-> cell-ID maths. Its twin is
apps/web/src/lib/data/grids.ts; both are tested against data/reference/grid_fixtures.json.

Conventions
- Regular lat/lon grids (WGS84); grid points sit on exact multiples of the spacing.
- Row 0 is the NORTHERNMOST row and column 0 the WESTERNMOST (PNG pixel order).
- Snapping rounds half UP in index space (``floor(x + 0.5)``), not banker's rounding, so
  Python and JavaScript's ``Math.round`` agree. A point exactly between two grid points
  therefore snaps to the southern row / eastern column.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Grid:
    name: str
    south: float
    north: float
    west: float
    east: float
    step: float

    @property
    def n_rows(self) -> int:
        return round((self.north - self.south) / self.step) + 1

    @property
    def n_cols(self) -> int:
        return round((self.east - self.west) / self.step) + 1

    def lat_of_row(self, row: int) -> float:
        return self.north - row * self.step

    def lon_of_col(self, col: int) -> float:
        return self.west + col * self.step

    def contains_rc(self, row: int, col: int) -> bool:
        return 0 <= row < self.n_rows and 0 <= col < self.n_cols

    def to_rc(self, lat: float, lon: float) -> tuple[int, int] | None:
        """Nearest grid point as (row, col), or None if it falls outside the grid."""
        row = math.floor((self.north - lat) / self.step + 0.5)
        col = math.floor((lon - self.west) / self.step + 0.5)
        if not self.contains_rc(row, col):
            return None
        return row, col

    def snap(self, lat: float, lon: float) -> tuple[float, float] | None:
        rc = self.to_rc(lat, lon)
        if rc is None:
            return None
        return self.lat_of_row(rc[0]), self.lon_of_col(rc[1])

    def cell_id_at(self, row: int, col: int) -> str:
        if not self.contains_rc(row, col):
            raise ValueError(f"({row}, {col}) is outside grid {self.name}")
        return format_cell_id(self.lat_of_row(row), self.lon_of_col(col))

    def cell_id(self, lat: float, lon: float) -> str | None:
        rc = self.to_rc(lat, lon)
        return None if rc is None else self.cell_id_at(*rc)

    def rc_of_cell_id(self, cell_id: str) -> tuple[int, int]:
        lat, lon = parse_cell_id(cell_id)
        rc = self.to_rc(lat, lon)
        if rc is None or self.snap(lat, lon) != (lat, lon):
            raise ValueError(f"{cell_id} is not a cell of grid {self.name}")
        return rc


G1 = Grid("G1", south=-90, north=90, west=-180, east=179, step=1.0)
R25 = Grid("R25", south=0, north=55, west=40, east=110, step=0.25)
O25 = Grid("O25", south=5, north=45, west=55, east=100, step=0.25)
S05 = Grid("S05", south=0, north=55, west=40, east=110, step=0.5)

GRIDS: dict[str, Grid] = {g.name: g for g in (G1, R25, O25, S05)}

# B1: 1.0 degree pooling blocks over O25, each 4 x 4 cells (40 x 45 blocks). O25 has 161 x 181
# cells, so the last row (lat 5) and last column (lon 100) are one cell past the final full
# block; they are folded into the last block rather than forming a 41st/46th block.
B1_ROWS = 40
B1_COLS = 45
_B1_FACTOR = 4

_CELL_ID_RE = re.compile(r"^([+-]\d{2}\.\d{2})([+-]\d{3}\.\d{2})$")


def format_cell_id(lat: float, lon: float) -> str:
    """``"{lat:+06.2f}{lon:+07.2f}"``, e.g. ``+19.50+073.75``."""
    return f"{lat + 0.0:+06.2f}{lon + 0.0:+07.2f}"


def parse_cell_id(cell_id: str) -> tuple[float, float]:
    m = _CELL_ID_RE.match(cell_id)
    if m is None:
        raise ValueError(f"malformed cell id: {cell_id!r}")
    return float(m.group(1)), float(m.group(2))


def b1_block(row: int, col: int) -> tuple[int, int]:
    """B1 block (row, col) containing O25 cell (row, col)."""
    if not O25.contains_rc(row, col):
        raise ValueError(f"({row}, {col}) is outside O25")
    return min(row // _B1_FACTOR, B1_ROWS - 1), min(col // _B1_FACTOR, B1_COLS - 1)

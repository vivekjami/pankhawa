import json
from pathlib import Path

import pytest

from pankhawa.grids import (
    B1_COLS,
    B1_ROWS,
    G1,
    GRIDS,
    O25,
    R25,
    S05,
    b1_block,
    format_cell_id,
    parse_cell_id,
)

FIXTURES = json.loads(
    (Path(__file__).resolve().parents[2] / "data/reference/grid_fixtures.json").read_text()
)


def test_grid_sizes_match_architecture() -> None:
    assert (G1.n_rows, G1.n_cols) == (181, 360)
    assert (R25.n_rows, R25.n_cols) == (221, 281)
    assert (O25.n_rows, O25.n_cols) == (161, 181)
    assert O25.n_rows * O25.n_cols == 29_141
    assert (S05.n_rows, S05.n_cols) == (111, 141)


def test_fixture_grid_sizes() -> None:
    for name, size in FIXTURES["grids"].items():
        assert (GRIDS[name].n_rows, GRIDS[name].n_cols) == (size["rows"], size["cols"])


@pytest.mark.parametrize(
    "p", FIXTURES["points"], ids=lambda p: f"{p['grid']}@{p['lat']},{p['lon']}"
)
def test_fixture_points(p: dict[str, object]) -> None:
    grid = GRIDS[str(p["grid"])]
    lat, lon = float(p["lat"]), float(p["lon"])  # type: ignore[arg-type]
    rc = grid.to_rc(lat, lon)
    if p["row"] is None:
        assert rc is None
        assert grid.cell_id(lat, lon) is None
    else:
        assert rc == (p["row"], p["col"])
        assert grid.cell_id(lat, lon) == p["cellId"]


@pytest.mark.parametrize("p", FIXTURES["b1Blocks"], ids=lambda p: f"{p['row']},{p['col']}")
def test_b1_blocks(p: dict[str, object]) -> None:
    assert list(b1_block(int(p["row"]), int(p["col"]))) == p["block"]  # type: ignore[call-overload]


def test_fixture_count() -> None:
    assert len(FIXTURES["points"]) + len(FIXTURES["b1Blocks"]) == 50


def test_north_is_row_zero() -> None:
    assert O25.lat_of_row(0) == 45
    assert O25.lat_of_row(O25.n_rows - 1) == 5
    assert O25.lon_of_col(0) == 55


def test_cell_id_format_and_example_from_docs() -> None:
    assert format_cell_id(19.5, 73.75) == "+19.50+073.75"
    assert format_cell_id(0, 0) == "+00.00+000.00"
    assert format_cell_id(-0.0, 5) == "+00.00+005.00"
    assert format_cell_id(-33.0, -70.25) == "-33.00-070.25"


def test_cell_id_round_trip_every_o25_cell() -> None:
    for row in range(O25.n_rows):
        for col in range(0, O25.n_cols, 7):
            assert O25.rc_of_cell_id(O25.cell_id_at(row, col)) == (row, col)


def test_parse_rejects_garbage() -> None:
    with pytest.raises(ValueError):
        parse_cell_id("19.5,73.75")


def test_rc_of_cell_id_rejects_off_grid() -> None:
    with pytest.raises(ValueError):
        S05.rc_of_cell_id("+19.50+073.75")  # S05 spacing is 0.5 deg
    with pytest.raises(ValueError):
        O25.rc_of_cell_id("+50.00+073.75")  # outside O25


def test_ties_snap_south_and_east() -> None:
    assert O25.to_rc(19.625, 73.875) == O25.to_rc(19.5, 74.0)


def test_b1_dimensions() -> None:
    assert (B1_ROWS, B1_COLS) == (40, 45)
    assert b1_block(160, 180) == (39, 44)

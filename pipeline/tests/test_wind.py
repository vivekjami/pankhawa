import numpy as np
import pytest

from pankhawa.grids import G1, R25
from pankhawa.process import wind


def global_field() -> wind.Array:
    """Value encodes its own position: lat*1000 + lon (lon 0..359.75)."""
    lat = 90 - np.arange(wind.GLOBAL_ROWS, dtype=np.float32) / 4
    lon = np.arange(wind.GLOBAL_COLS, dtype=np.float32) / 4
    return (lat[:, None] * 1000 + lon[None, :]).astype(np.float32)


def test_cut_r25_shape_and_orientation() -> None:
    out = wind.cut_r25(global_field())
    assert out.shape == (R25.n_rows, R25.n_cols)
    assert out[0, 0] == pytest.approx(55 * 1000 + 40)  # north-west corner
    assert out[-1, -1] == pytest.approx(0 * 1000 + 110)  # south-east corner


def test_to_g1_shape_and_longitude_roll() -> None:
    out = wind.to_g1(global_field())
    assert out.shape == (G1.n_rows, G1.n_cols)
    assert out[0, 0] == pytest.approx(90 * 1000 + 180)  # (90N, -180) is native lon 180E
    assert out[0, 180] == pytest.approx(90 * 1000 + 0)  # lon 0
    assert out[90, 180 + 73] == pytest.approx(0 * 1000 + 73)  # equator, 73E
    assert out[-1, -1] == pytest.approx(-90 * 1000 + 179)


def test_round_trip_within_tolerance() -> None:
    rng = np.random.default_rng(0)
    u = rng.uniform(-24, 32, (221, 281)).astype(np.float32)
    v = rng.uniform(-20, 22, (221, 281)).astype(np.float32)
    png, r = wind.encode(u, v)
    du, dv = wind.decode(png, r)
    assert float(np.abs(du - u).max()) < 0.3
    assert float(np.abs(dv - v).max()) < 0.3


def test_range_rounds_outwards() -> None:
    u = np.array([[-1.04, 2.01]], dtype=np.float32)
    v = np.array([[0.0, 0.0]], dtype=np.float32)
    r = wind.value_range(u, v)
    assert (r.u_min, r.u_max) == (-1.1, 2.1)


def test_constant_field_does_not_divide_by_zero() -> None:
    a = np.full((4, 4), 3.0, dtype=np.float32)
    png, r = wind.encode(a, a)
    du, _ = wind.decode(png, r)
    assert float(np.abs(du - a).max()) < 0.3


def test_rejects_non_global_input() -> None:
    with pytest.raises(ValueError):
        wind.cut_r25(np.zeros((10, 10), dtype=np.float32))

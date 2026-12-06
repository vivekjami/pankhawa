"""GRIB reading and per-frame processing, using synthetic GRIB2 files (no network)."""

import json
from datetime import UTC, datetime
from pathlib import Path

import eccodes
import numpy as np
import pytest

from pankhawa.process import grib, wind

VALID = datetime(2026, 12, 6, 6, tzinfo=UTC)


def lon_of_col(lon0: float) -> np.ndarray:
    return ((lon0 + np.arange(1440) * 0.25) % 360).astype(np.float32)


def values_for(kind: str, lon0: float) -> np.ndarray:
    """u encodes the longitude (wrapped to -180..180, /10); v encodes the latitude (/10)."""
    lon = lon_of_col(lon0)
    lon = np.where(lon >= 180, lon - 360, lon)
    lat = 90 - np.arange(721, dtype=np.float32) * 0.25
    u = np.broadcast_to(lon[None, :] / 10, (721, 1440))
    v = np.broadcast_to(lat[:, None] / 10, (721, 1440))
    return np.ascontiguousarray(u if kind == "u" else v, dtype=np.float32)


def message(short: str, type_of_level: str, level: int, values: np.ndarray, lon0: float) -> bytes:
    sample = "regular_ll_pl_grib2" if type_of_level == "isobaricInhPa" else "regular_ll_sfc_grib2"
    h = eccodes.codes_grib_new_from_samples(sample)
    try:
        eccodes.codes_set(h, "Ni", 1440)
        eccodes.codes_set(h, "Nj", 721)
        eccodes.codes_set(h, "iScansNegatively", 0)
        eccodes.codes_set(h, "jScansPositively", 0)
        eccodes.codes_set(h, "latitudeOfFirstGridPointInDegrees", 90.0)
        eccodes.codes_set(h, "latitudeOfLastGridPointInDegrees", -90.0)
        eccodes.codes_set(h, "longitudeOfFirstGridPointInDegrees", lon0)
        eccodes.codes_set(h, "longitudeOfLastGridPointInDegrees", (lon0 - 0.25) % 360)
        eccodes.codes_set(h, "iDirectionIncrementInDegrees", 0.25)
        eccodes.codes_set(h, "jDirectionIncrementInDegrees", 0.25)
        eccodes.codes_set(h, "shortName", short)
        eccodes.codes_set(h, "typeOfLevel", type_of_level)
        eccodes.codes_set(h, "level", level)
        eccodes.codes_set(h, "bitsPerValue", 16)
        eccodes.codes_set_values(h, values.ravel().astype(np.float64))
        return bytes(eccodes.codes_get_message(h))
    finally:
        eccodes.codes_release(h)


def write_grib(path: Path, lon0: float, skip: str | None = None) -> Path:
    msgs = []
    for k in ("u", "v"):
        vals = values_for(k, lon0)
        if skip != "sfc":
            msgs.append(message(f"10{k}", "heightAboveGround", 10, vals, lon0))
        for lvl in (925, 850, 700):
            if skip == f"p{lvl}":
                continue
            msgs.append(message(k, "isobaricInhPa", lvl, vals, lon0))
    path.write_bytes(b"".join(msgs))
    return path


@pytest.mark.parametrize("lon0", [0.0, 180.0], ids=["gfs-origin-0E", "ecmwf-origin-180E"])
def test_read_normalises_longitude_origin(tmp_path: Path, lon0: float) -> None:
    fields = grib.read_wind(write_grib(tmp_path / "s.grib2", lon0))
    assert set(fields) == {"sfc", "p925", "p850", "p700"}
    u, v = fields["p850"]
    assert u.shape == (721, 1440)
    # canonical: column 0 is 0E, column 720 is 180E (= -180 in our encoding), row 0 is 90N
    assert u[0, 0] == pytest.approx(0.0, abs=0.01)
    assert u[0, 4 * 73] == pytest.approx(7.3, abs=0.01)  # 73E
    assert u[0, 720] == pytest.approx(-18.0, abs=0.01)  # 180 -> -180
    assert v[0, 0] == pytest.approx(9.0, abs=0.01) and v[-1, 0] == pytest.approx(-9.0, abs=0.01)


def test_both_origins_give_identical_output(tmp_path: Path) -> None:
    a = grib.read_wind(write_grib(tmp_path / "a.grib2", 0.0))
    b = grib.read_wind(write_grib(tmp_path / "b.grib2", 180.0))
    for lvl in a:
        np.testing.assert_allclose(a[lvl][0], b[lvl][0], atol=0.01)
        np.testing.assert_allclose(a[lvl][1], b[lvl][1], atol=0.01)


def test_missing_level_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(grib.GribLayoutError, match="p850"):
        grib.read_wind(write_grib(tmp_path / "s.grib2", 0.0, skip="p850"))
    # p925 is optional
    assert "p925" not in grib.read_wind(write_grib(tmp_path / "t.grib2", 0.0, skip="p925"))


def test_unsupported_layout_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(grib.GribLayoutError):
        grib.canonical(np.zeros((721, 1440), dtype=np.float32), 0.1)


def test_end_to_end_frame_round_trip(tmp_path: Path) -> None:
    pub = tmp_path / "publish"
    fields = grib.read_wind(write_grib(tmp_path / "s.grib2", 180.0))
    ranges, written = wind.process_frame(fields, "ecmwf-x", VALID, pub)
    assert len(written) == 6  # 3 levels x 2 grids
    assert set(ranges) == {"sfc", "p850", "p700"}
    r25 = (pub / wind.frame_key("ecmwf-x", "r25", "p850", VALID)).read_bytes()
    u, v = wind.decode(
        r25,
        wind.Range(
            **{
                "u_min": ranges["p850"]["uMin"],
                "u_max": ranges["p850"]["uMax"],
                "v_min": ranges["p850"]["vMin"],
                "v_max": ranges["p850"]["vMax"],
            }
        ),
    )
    assert u.shape == (221, 281)
    # R25 north-west corner is 55N, 40E: u = 4.0, v = 5.5, within the 0.3 m/s tolerance
    assert u[0, 0] == pytest.approx(4.0, abs=0.3)
    assert v[0, 0] == pytest.approx(5.5, abs=0.3)
    assert u[-1, -1] == pytest.approx(11.0, abs=0.3) and v[-1, -1] == pytest.approx(0.0, abs=0.3)
    g1 = (pub / wind.frame_key("ecmwf-x", "g1", "p850", VALID)).read_bytes()
    gu, _ = wind.decode(
        g1,
        wind.Range(
            ranges["p850"]["uMin"],
            ranges["p850"]["uMax"],
            ranges["p850"]["vMin"],
            ranges["p850"]["vMax"],
        ),
    )
    assert gu.shape == (181, 360)
    assert gu[0, 0] == pytest.approx(-18.0, abs=0.3)  # (90N, -180)
    assert gu[0, 180] == pytest.approx(0.0, abs=0.3)  # lon 0


def test_meta_validates_against_schema(tmp_path: Path) -> None:
    from jsonschema import Draft202012Validator

    schema = json.loads(
        (Path(__file__).resolve().parents[1] / "schemas/wind-meta.schema.json").read_text()
    )
    fields = grib.read_wind(write_grib(tmp_path / "s.grib2", 0.0))
    ranges, _ = wind.process_frame(fields, "gfs-20261206T00Z", VALID, tmp_path)
    meta = wind.build_meta("gfs-20261206T00Z", "NOAA GFS", {wind.stamp(VALID): ranges})
    Draft202012Validator(schema).validate(meta)
    path = wind.write_meta(meta, tmp_path)
    assert path == tmp_path / "v1/wind/gfs-20261206T00Z/meta.json"

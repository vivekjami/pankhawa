"""Wind grid cutting and 8-bit PNG encoding (ARCHITECTURE §9.1).

Input fields are global 0.25 degree arrays as published by NOAA GFS / ECMWF open data:
721 x 1440, row 0 = 90N, column 0 = 0E. Output arrays follow our grid convention
(row 0 = north, see pankhawa.grids).
"""

from __future__ import annotations

import io
import json
import math
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt
from PIL import Image

from pankhawa.grids import G1, R25

Array = npt.NDArray[np.float32]

GLOBAL_ROWS = 721
GLOBAL_COLS = 1440
_PER_DEG = 4  # 0.25 degree source grid


@dataclass(frozen=True)
class Range:
    u_min: float
    u_max: float
    v_min: float
    v_max: float

    def as_meta(self) -> dict[str, float]:
        return {"uMin": self.u_min, "uMax": self.u_max, "vMin": self.v_min, "vMax": self.v_max}


def cut_r25(field: Array) -> Array:
    """R25 (0-55N, 40-110E, 221 x 281) straight from the native 0.25 degree grid."""
    _check_global(field)
    row0 = round((90 - R25.north) * _PER_DEG)
    col0 = round(R25.west * _PER_DEG)
    return field[row0 : row0 + R25.n_rows, col0 : col0 + R25.n_cols].copy()


def to_g1(field: Array) -> Array:
    """G1 (global 1 degree, 181 x 360, lon -180..179).

    Takes every 4th native grid point, so G1 points are exact GFS/IFS values on the
    documented whole-degree grid. (A 4 x 4 block mean of a 721 x 1440 point grid would
    give 180 x 360, not the 181 x 360 G1 defines.)
    """
    _check_global(field)
    sub = field[::_PER_DEG, ::_PER_DEG]  # 181 x 360, lon 0..359
    return np.roll(sub, G1.n_cols // 2, axis=1).copy()  # lon -180..179


def value_range(u: Array, v: Array) -> Range:
    """Per-component min/max rounded outwards to 0.1 m/s."""

    def lo(a: Array) -> float:
        return math.floor(float(a.min()) * 10) / 10

    def hi(a: Array) -> float:
        return math.ceil(float(a.max()) * 10) / 10

    return Range(lo(u), hi(u), lo(v), hi(v))


def encode(u: Array, v: Array, rng: Range | None = None) -> tuple[bytes, Range]:
    """R = u, G = v scaled to 0-255 over the range; B = 0; A = 255."""
    if u.shape != v.shape or u.ndim != 2:
        raise ValueError("u and v must be 2-D arrays of the same shape")
    rng = rng or value_range(u, v)
    rgba = np.zeros((*u.shape, 4), dtype=np.uint8)
    rgba[..., 0] = _scale(u, rng.u_min, rng.u_max)
    rgba[..., 1] = _scale(v, rng.v_min, rng.v_max)
    rgba[..., 3] = 255
    buf = io.BytesIO()
    Image.fromarray(rgba, "RGBA").save(buf, format="PNG", optimize=True)
    return buf.getvalue(), rng


def decode(png: bytes, rng: Range) -> tuple[Array, Array]:
    img = np.asarray(Image.open(io.BytesIO(png)).convert("RGBA"), dtype=np.float32)
    u = rng.u_min + img[..., 0] / 255 * (rng.u_max - rng.u_min)
    v = rng.v_min + img[..., 1] / 255 * (rng.v_max - rng.v_min)
    return u.astype(np.float32), v.astype(np.float32)


def _scale(a: Array, lo: float, hi: float) -> npt.NDArray[np.uint8]:
    span = hi - lo
    if span <= 0:
        return np.zeros(a.shape, dtype=np.uint8)
    return np.clip(np.rint(255 * (a - lo) / span), 0, 255).astype(np.uint8)


def _check_global(field: Array) -> None:
    if field.shape != (GLOBAL_ROWS, GLOBAL_COLS):
        raise ValueError(f"expected {(GLOBAL_ROWS, GLOBAL_COLS)}, got {field.shape}")


# ---- per-frame processing (A§9.1 steps 2-7) ---------------------------------------------

OUTPUT_LEVELS = ("sfc", "p850", "p700")  # p925 is a model feature only (A§5.3)


def stamp(t: datetime) -> str:
    return t.astimezone(UTC).strftime("%Y%m%dT%HZ")


def frame_key(run_id: str, grid: str, level: str, valid: datetime) -> str:
    return f"v1/wind/{run_id}/{grid}/{level}/{stamp(valid)}.png"


def process_frame(
    fields: dict[str, tuple[Array, Array]], run_id: str, valid: datetime, publish_dir: Path
) -> tuple[dict[str, dict[str, float]], list[Path]]:
    """Cut R25, subsample G1, encode and write PNGs under ``publish_dir``.

    Returns (per-level value ranges for meta.json, written files). Both grids of a level share
    one range, because ``meta.json`` stores a single range per level and frame.
    """
    ranges: dict[str, dict[str, float]] = {}
    written: list[Path] = []
    for level in OUTPUT_LEVELS:
        u, v = fields[level]
        r25 = (cut_r25(u), cut_r25(v))
        g1 = (to_g1(u), to_g1(v))
        rng = value_range(
            np.concatenate([r25[0].ravel(), g1[0].ravel()]),
            np.concatenate([r25[1].ravel(), g1[1].ravel()]),
        )
        for grid, (uu, vv) in (("r25", r25), ("g1", g1)):
            png, _ = encode(uu, vv, rng)
            path = publish_dir / frame_key(run_id, grid, level, valid)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(png)
            written.append(path)
        ranges[level] = rng.as_meta()
    return ranges, written


def build_meta(run_id: str, model: str, frames: dict[str, dict[str, Any]]) -> dict[str, Any]:
    return {
        "run": run_id,
        "model": model,
        "grids": {
            "r25": {"west": 40, "south": 0, "east": 110, "north": 55, "width": 281, "height": 221},
            "g1": {
                "west": -180,
                "south": -90,
                "east": 179,
                "north": 90,
                "width": 360,
                "height": 181,
            },
        },
        "frames": frames,
    }


def write_meta(meta: dict[str, Any], publish_dir: Path) -> Path:
    path = publish_dir / "v1" / "wind" / str(meta["run"]) / "meta.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(meta, indent=1) + "\n", encoding="utf-8")
    return path

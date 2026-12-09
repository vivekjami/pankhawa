"""Weather-rules migration outlook, ``outlook-v0.x`` (ADR-013).

The trained outlook (ARCHITECTURE §10, Phase 2) needs the eBird Basic Dataset and ERA5 history.
Until it exists, this scores each O25 land cell for each of the next three nights from the
forecast alone, with rules that follow what is well established about nocturnal migration:

- birds take off on nights with a **tailwind** along their seasonal heading and hold back in
  headwinds (outside the main seasons, when there is no heading, light winds score well and
  strong winds badly);
- **rain** overnight grounds them;
- **heavy cloud** makes navigation harder; clear skies help;
- in autumn, the first night after a **cold front** (pressure rising) brings big movements.

It is not a bird count and not a trained model. It writes the same files as the trained model
will (ARCHITECTURE §8.5), so the web app needs no special case beyond its wording.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

from pankhawa.grids import O25, format_cell_id
from pankhawa.process.wind import Array

MODEL_VERSION = "outlook-v0.1.0"

# O25 inside the canonical global layout (row 0 = 90N, column 0 = 0E, 0.25 degrees).
_ROW0 = round((90 - O25.north) / O25.step)
_COL0 = round(O25.west / O25.step)

Heading = tuple[float, float]
SOUTH: Heading = (0.0, -1.0)
NORTH: Heading = (0.0, 1.0)

LEAD = (1.0, 0.85, 0.7)  # nights 1, 2, 3 (ARCHITECTURE §10.6)
RULES_CONFIDENCE = 0.5  # untrained rules never reach "high" confidence
REASON_MIN = 0.05  # contributions below this are left out of the reasons tiles


def cut_o25(field: Array) -> Array:
    """The O25 window (161 x 181) of a canonical global field."""
    return field[_ROW0 : _ROW0 + O25.n_rows, _COL0 : _COL0 + O25.n_cols]


def heading_for(month: int) -> Heading | None:
    """Mean migration heading for a month 1-12; ``None`` outside the main seasons.

    Same defaults as the web app's tailwind mode (``apps/web/src/lib/wind/tailwind.ts``).
    """
    if 9 <= month <= 11:
        return SOUTH
    if 3 <= month <= 5:
        return NORTH
    return None


@dataclass(frozen=True)
class NightWeather:
    """Forecast weather for one night on O25. All arrays are 161 x 181."""

    u850: Array  # m/s, at about local sunset + 3 h
    v850: Array
    rain_mm: Array  # total precipitation over the night (mm)
    cloud: Array  # total cloud cover 0-1, mean over the evening
    msl_rise_hpa: Array | None  # 24 h change in sea-level pressure (hPa); None if unknown


def terms(w: NightWeather, heading: Heading | None) -> dict[str, Array]:
    """Each rule's contribution to the night's score, by reason key (positive helps)."""
    out: dict[str, npt.NDArray[np.floating]] = {}
    if heading is not None:
        tail = w.u850 * heading[0] + w.v850 * heading[1]
        out["tail"] = np.clip(tail / 4.0, -1.5, 1.5)
    else:
        speed = np.hypot(w.u850, w.v850)
        out["light_winds"] = np.where(speed < 5.0, 0.3, 0.0)
        out["strong_winds_p850"] = -np.clip((speed - 8.0) / 8.0, 0.0, 1.0)
    out["rain_night"] = -1.5 * np.clip(w.rain_mm / 4.0, 0.0, 1.0)
    out["cloud"] = np.where(w.cloud < 0.2, 0.25, -0.5 * np.clip((w.cloud - 0.5) / 0.5, 0.0, 1.0))
    if heading == SOUTH and w.msl_rise_hpa is not None:
        out["after_front"] = np.where(w.msl_rise_hpa > 2.0, 0.4, 0.0)
    return {k: v.astype(np.float32) for k, v in out.items()}


BASE_SCORE = 0.2


def score(t: dict[str, Array], in_season: bool) -> Array:
    """Night score on the trained model's -2..+2 scale. Off-season scores are capped at +1."""
    total = np.full_like(next(iter(t.values())), BASE_SCORE)
    for v in t.values():
        total += v
    out: Array = np.clip(total, -2.0, 2.0 if in_season else 1.0).astype(np.float32)
    return out


# Rating thresholds on the score: Low < -0.5 <= Normal < 0.5 <= Good < 1.0 <= Big
THRESHOLDS = (-0.5, 0.5, 1.0)


def rating(s: Array) -> npt.NDArray[np.uint8]:
    return np.digitize(s, THRESHOLDS).astype(np.uint8)


def confidence(night: int) -> float:
    return RULES_CONFIDENCE * LEAD[night - 1]


def band(conf: float) -> str:
    return "high" if conf >= 0.6 else "medium" if conf >= 0.3 else "low"


def encode(s: Array, conf: float, land: npt.NDArray[np.bool_]) -> npt.NDArray[np.uint8]:
    """RGBA night image (ARCHITECTURE §8.5): R score, G confidence, B rating, A land mask."""
    rgba = np.zeros((*s.shape, 4), dtype=np.uint8)
    rgba[..., 0] = np.where(land, np.rint((np.clip(s, -2, 2) + 2) / 4 * 250), 255)
    rgba[..., 1] = np.where(land, round(conf * 250), 0)
    rgba[..., 2] = np.where(land, rating(s), 0)
    rgba[..., 3] = np.where(land, 255, 0)
    return rgba


def reason_key(term: str, value: float) -> str:
    """Map a rule and its contribution to a reason template key."""
    if term == "tail":
        if value >= 0.75:
            return "tail_p850_strong"
        return "tail_p850_moderate" if value > 0 else "headwind_p850"
    if term == "cloud":
        return "clear_sky" if value > 0 else "cloudy"
    return term


def reasons_tiles(
    run_id: str,
    nights: list[dict[str, Array]],
    land: npt.NDArray[np.bool_],
) -> dict[str, dict[str, object]]:
    """``{"{lat0}_{lon0}": tile}`` with the top three reasons per land cell and night."""
    tiles: dict[str, dict[str, object]] = {}
    rows, cols = np.nonzero(land)
    for r, c in zip(rows.tolist(), cols.tolist(), strict=True):
        lat = O25.lat_of_row(r)
        lon = O25.lon_of_col(c)
        cell: dict[str, object] = {}
        for n, t in enumerate(nights, start=1):
            parts = [(k, float(v[r, c])) for k, v in t.items()]
            parts = [p for p in parts if abs(p[1]) >= REASON_MIN]
            parts.sort(key=lambda p: -abs(p[1]))
            if not parts:
                continue
            top = parts[:3]
            cell[f"n{n}"] = {
                "r": [reason_key(k, v) for k, v in top],
                "s": [round(v, 2) for _, v in top],
                "c": band(confidence(n)),
            }
        if not cell:
            continue
        key = f"{int(np.floor(lat / 5) * 5)}_{int(np.floor(lon / 5) * 5)}"
        tile = tiles.setdefault(key, {"run": run_id, "tile": [], "cells": {}})
        if not tile["tile"]:
            tile["tile"] = [int(np.floor(lat / 5) * 5), int(np.floor(lon / 5) * 5)]
        cells = tile["cells"]
        assert isinstance(cells, dict)
        cells[format_cell_id(lat, lon)] = cell
    return tiles
